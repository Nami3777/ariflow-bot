import asyncio
import logging
from pathlib import Path
from config import BOT_TOKEN
from orchestrator import build_application

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    level=logging.INFO,
)

LOGS_DIR = Path(__file__).parent / "logs"


async def main():
    LOGS_DIR.mkdir(exist_ok=True)
    app = build_application(BOT_TOKEN)
    print("FloorPulse is running. Press Ctrl+C to stop.")
    async with app:
        await app.start()
        await app.updater.start_polling(drop_pending_updates=True)
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            pass
        finally:
            await app.updater.stop()
            await app.stop()


if __name__ == "__main__":
    asyncio.run(main())
