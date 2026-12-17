"""Pont entre le protocole A2A et la logique métier.

Cycle de vie d'une tâche :
  submitted -> working -> (artefacts publiés) -> completed
                       -> input-required  (notes vides ou inexploitables : le client complète)
                       -> rejected        (métadonnées invalides)
"""

import logging

from a2a.helpers import get_data_parts, new_data_part, new_raw_part, new_task, new_text_part
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.events import EventQueue
from a2a.server.tasks import TaskUpdater
from a2a.types import TaskState
from pydantic import ValidationError

from agent_to_agent.extraction import ObservationExtractor, RuleBasedExtractor
from agent_to_agent.models import InspectionContext, Severity
from agent_to_agent.reports import XLSX_MEDIA_TYPE, render_markdown, render_xlsx

logger = logging.getLogger(__name__)


class InspectionAgentExecutor(AgentExecutor):
    def __init__(self, extractor: ObservationExtractor | None = None) -> None:
        self._extractor = extractor or RuleBasedExtractor()

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        assert context.message is not None and context.task_id and context.context_id
        if context.current_task is None:
            await event_queue.enqueue_event(
                new_task(
                    context.task_id,
                    context.context_id,
                    TaskState.TASK_STATE_SUBMITTED,
                    history=[context.message],
                )
            )
        updater = TaskUpdater(event_queue, context.task_id, context.context_id)

        def say(text: str):
            return updater.new_agent_message([new_text_part(text)])

        try:
            inspection_ctx = self._read_context(context)
        except ValidationError as exc:
            await updater.reject(say(f"Métadonnées invalides : {exc.errors(include_url=False)}"))
            return

        notes = context.get_user_input().strip()
        if not notes:
            await updater.requires_input(say("Envoyez vos notes de terrain (une observation par ligne)."))
            return

        await updater.start_work(say("Analyse des notes de terrain…"))
        report = self._extractor.extract(notes, inspection_ctx)
        if not report.observations:
            await updater.requires_input(say("Aucune observation exploitable : reformulez vos notes."))
            return

        await updater.update_status(
            TaskState.TASK_STATE_WORKING,
            say(f"{len(report.observations)} observation(s) structurée(s), génération des livrables…"),
        )
        await updater.add_artifact(
            [new_data_part(report.model_dump(mode="json"), media_type="application/json")],
            name="inspection.json",
        )
        await updater.add_artifact(
            [new_text_part(render_markdown(report), media_type="text/markdown")],
            name="rapport.md",
        )
        await updater.add_artifact(
            [new_raw_part(render_xlsx(report), media_type=XLSX_MEDIA_TYPE, filename="inspection.xlsx")],
            name="inspection.xlsx",
        )

        s = report.summary
        await updater.complete(
            say(
                f"Rapport prêt : {s[Severity.CRITIQUE]} critique(s), {s[Severity.MAJEUR]} majeur(s), "
                f"{s[Severity.MINEUR]} mineur(s), {s[Severity.INFO]} info."
            )
        )
        logger.info("task %s completed, %d observations", context.task_id, len(report.observations))

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        assert context.task_id and context.context_id
        await TaskUpdater(event_queue, context.task_id, context.context_id).cancel()

    @staticmethod
    def _read_context(context: RequestContext) -> InspectionContext:
        """Fusionne les DataParts du message (le dernier gagne) en `InspectionContext`."""
        merged: dict = {}
        for data in get_data_parts(context.message.parts):
            if isinstance(data, dict):
                merged.update(data)
        return InspectionContext.model_validate(merged)
