"""LiveKit voice adapter for the After-Hours Receptionist.

STATUS: UNTESTED. This file has never been run against a real LiveKit room.
It needs provider keys and accounts that this demo does not use. Everything
that decides what the receptionist says lives in receptionist/logic.py, which
is tested without any of this.

Design: no language model writes the replies. The speech-to-text result for
each caller turn is passed to Receptionist.reply(), and the returned text is
spoken exactly as written. That is what keeps prices and visit times from
being invented.

Written against the LiveKit Agents 1.x API shown in
https://github.com/livekit/agents (Apache 2.0). See NOTICE.

Run (after filling in .env from .env.example):
    python agent/voice_agent.py dev
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from livekit.agents import (  # noqa: E402
    Agent,
    AgentServer,
    AgentSession,
    JobContext,
    cli,
    inference,
)
from livekit.agents.llm import StopResponse  # noqa: E402

from receptionist import Receptionist, load_sample_config  # noqa: E402

SUMMARY_DIR = Path(__file__).resolve().parent.parent / "call_summaries"


class ReceptionistAgent(Agent):
    def __init__(self, bot: Receptionist) -> None:
        # Instructions are required by the base class but unused: the LLM never runs.
        super().__init__(instructions="Speak only the text supplied by the receptionist logic.")
        self.bot = bot
        self.saved = False

    async def on_user_turn_completed(self, turn_ctx, new_message) -> None:
        reply = self.bot.reply(new_message.text_content or "")
        await self.session.say(reply)
        if self.bot.done:
            self.save_summary()
        raise StopResponse()  # skip the LLM, we already answered

    def save_summary(self) -> None:
        """Writes the call summary once. Called when the bot finishes and again when the session closes."""
        if self.saved:
            return
        self.saved = True
        SUMMARY_DIR.mkdir(exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        (SUMMARY_DIR / f"call-{stamp}.json").write_text(json.dumps(self.bot.summary(), indent=2))
        (SUMMARY_DIR / f"call-{stamp}.txt").write_text(self.bot.summary_text())


server = AgentServer()


@server.rtc_session()
async def entrypoint(ctx: JobContext):
    bot = Receptionist(load_sample_config())  # swap in the real company config here
    session = AgentSession(
        vad=inference.VAD(),
        stt=inference.STT("deepgram/nova-3", language="en"),
        tts=inference.TTS("cartesia/sonic-3", voice="9626c31c-bec5-4cca-baa8-f8ba9e84c8bc"),
    )
    agent = ReceptionistAgent(bot)

    @session.on("close")
    def _on_close(_event) -> None:
        # Caller hung up, went silent or the connection dropped. Still tell the Owner.
        bot.hangup()
        agent.save_summary()

    @session.on("user_state_changed")
    def _on_user_state(event) -> None:
        # LiveKit gives no turn for silence, so ask the logic what to say when the caller goes quiet.
        if event.new_state == "away" and not bot.done:
            session.say(bot.reply(""))
            if bot.done:
                agent.save_summary()

    await session.start(agent=agent, room=ctx.room)
    # The AI disclosure is the first thing spoken, and the caller cannot talk over it.
    await session.say(bot.start(), allow_interruptions=False)


if __name__ == "__main__":
    cli.run_app(server)
