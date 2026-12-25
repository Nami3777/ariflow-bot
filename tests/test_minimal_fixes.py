import asyncio
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault("BOT_TOKEN", "test-token")
os.environ.setdefault("SUPERVISOR_IDS", "1")

from state import Operator, state  # noqa: E402
from agents.daily_briefing import build_briefing  # noqa: E402
from agents import rules_ack, shift_coordinator, sick_leave  # noqa: E402


def _operator(station="A-7", station_type="S-Beta"):
    return Operator(
        station=station,
        station_type=station_type,
        shift_start="14:30",
        shift_end="23:00",
        trn_start="17:30",
        trn_end="18:30",
        trn_sop="6",
        sop1="SOP#00033(90)",
        sop2="SOP#00016(160)",
        sop3="SOP#00001(110)",
        sop4="SOP#00020(80)",
        status="active",
    )


class MinimalFixTests(unittest.TestCase):
    def setUp(self):
        state.reset()
        shift_coordinator._pending_swaps.clear()

    def test_module_imports_and_briefing_logic(self):
        import agents.csv_parser  # noqa: F401
        import agents.dashboard  # noqa: F401
        import orchestrator  # noqa: F401
        import main  # noqa: F401

        op = _operator()
        text = build_briefing("Lina Park", op)
        self.assertIn("Lina Park", text)
        self.assertIn("Station A-7 — S-Beta", text)
        self.assertIn("Training Slot: 17:30–18:30", text)
        self.assertIn("SOP#00033", text)

    def test_audit_creates_logs_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "logs" / "audit.log"
            self.assertFalse(log_path.parent.exists())
            with patch.object(sick_leave, "AUDIT_LOG", log_path):
                sick_leave._audit("SICK: test")
            self.assertTrue(log_path.exists())
            self.assertIn("SICK: test", log_path.read_text())

            log_path2 = Path(tmp) / "missing" / "audit.log"
            with patch.object(shift_coordinator, "AUDIT_LOG", log_path2):
                shift_coordinator._audit("SWAP approved: test")
            self.assertTrue(log_path2.exists())

    def test_rules_ack_writes_audit_log(self):
        state.ack_version = 1
        state.pending_acks = {"Lina Park"}

        update = MagicMock()
        update.effective_user.id = 42
        update.message.reply_text = AsyncMock()
        context = MagicMock()
        context.args = ["ack_1"]

        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "logs" / "audit.log"
            with patch.object(rules_ack, "AUDIT_LOG", log_path), patch.object(
                rules_ack, "_chat_id_to_name", return_value="Lina Park"
            ):
                asyncio.run(rules_ack.handle_ack_deeplink(update, context))

            self.assertTrue(log_path.exists())
            contents = log_path.read_text()
            self.assertIn("ACK: Lina Park acknowledged rules v1.", contents)
            self.assertIn("Lina Park", state.ack_records)

    def test_approve_swap_parses_two_word_name(self):
        state.schedule_loaded = True
        state.operators["Emir Aslan"] = _operator(station="B-3", station_type="D-Beta")
        state.operators["Hamish"] = _operator(station="A-7", station_type="S-Beta")
        shift_coordinator._pending_swaps["Emir Aslan_Hamish"] = ("Emir Aslan", "Hamish")

        update = MagicMock()
        update.message.reply_text = AsyncMock()
        context = MagicMock()
        context.args = ["Emir", "Aslan_Hamish"]

        with tempfile.TemporaryDirectory() as tmp:
            log_path = Path(tmp) / "logs" / "audit.log"
            with patch.object(shift_coordinator, "AUDIT_LOG", log_path):
                asyncio.run(shift_coordinator.handle_approve_swap(update, context))

        self.assertEqual(state.operators["Emir Aslan"].station, "A-7")
        self.assertEqual(state.operators["Hamish"].station, "B-3")
        update.message.reply_text.assert_awaited_with("Swap approved: Emir Aslan ↔ Hamish.")
        self.assertNotIn("Emir Aslan_Hamish", shift_coordinator._pending_swaps)


if __name__ == "__main__":
    unittest.main()
