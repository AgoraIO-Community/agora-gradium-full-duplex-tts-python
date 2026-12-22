"""
Agent

High-level API for managing Agora Conversational AI Agents.
"""
import logging
import os
from typing import Any, Dict, List, Optional, Tuple

from agora_agent import AsyncAgora
from agora_agent.agentkit import Agent as AgoraAgent
from agora_agent.agentkit.vendors import AresSTT, GradiumSpeaker, GradiumTTS, OpenAI

logger = logging.getLogger("uvicorn.error")

# An Agora-managed OpenAI model: Agora supplies the OpenAI credentials, so the
# recipe sends no OpenAI key, URL or vendor.
MANAGED_LLM_MODEL = "gpt-4o-mini"

# The language Agora's built-in ASR (Ares) listens for. AgentKit sends the
# turn detection language as asr.language.
ASR_LANGUAGE = "en-US"

# Limits of the v3 API for RTC sessions.
MAX_CHANNEL_NAME_BYTES = 64
MAX_RTC_UID = 2147483647

# Default hosts. Voice IDs are public identifiers, not secrets, so they are
# hard-coded here and can be overridden with GRADIUM_VOICE_ID_1/2 and
# GRADIUM_SPEAKER_1_NAME/2_NAME.
DEFAULT_SPEAKER_1_NAME = "Sydney"
DEFAULT_SPEAKER_1_VOICE_ID = "jtEKaLYNn6iif5PR"  # flagship, feminine, en-US, joyful and airy
DEFAULT_SPEAKER_2_NAME = "John"
DEFAULT_SPEAKER_2_VOICE_ID = "KWJiFWu2O9nMPYcR"  # flagship, masculine, en-US, warm low radio-broadcaster


def _env_or(key: str, default: str) -> str:
    """An env value with whitespace trimmed. Empty or blank values count as unset."""
    return (os.getenv(key) or "").strip() or default


def gradium_config_from_env() -> Tuple[str, List[GradiumSpeaker]]:
    """Read the Gradium key and pick the two speakers.

    This function is the one place that decides which voices the agent uses.
    To pick voices another way (a per-user choice, a database lookup, a UI
    picker), replace the speaker selection below: the SDK just takes a list of
    GradiumSpeaker objects, each with a name and a Gradium voice ID.

    Only GRADIUM_API_KEY is required. Empty or whitespace-only values count as
    unset, so a blank line in .env falls back to the default.
    """
    api_key = (os.getenv("GRADIUM_API_KEY") or "").strip()
    if not api_key:
        raise ValueError("missing required Gradium settings: GRADIUM_API_KEY (set it in server/.env)")

    name_1 = _env_or("GRADIUM_SPEAKER_1_NAME", DEFAULT_SPEAKER_1_NAME)
    name_2 = _env_or("GRADIUM_SPEAKER_2_NAME", DEFAULT_SPEAKER_2_NAME)
    for env_name, value in (("GRADIUM_SPEAKER_1_NAME", name_1), ("GRADIUM_SPEAKER_2_NAME", name_2)):
        if "{" in value or "}" in value:
            raise ValueError(f'{env_name} "{value}" must not contain {{ or }}')
    if name_1 == name_2:
        raise ValueError(
            f'GRADIUM_SPEAKER_1_NAME and GRADIUM_SPEAKER_2_NAME must differ (both are "{name_1}")'
        )

    return api_key, [
        GradiumSpeaker(name=name_1, voice_id=_env_or("GRADIUM_VOICE_ID_1", DEFAULT_SPEAKER_1_VOICE_ID)),
        GradiumSpeaker(name=name_2, voice_id=_env_or("GRADIUM_VOICE_ID_2", DEFAULT_SPEAKER_2_VOICE_ID)),
    ]


def build_system_prompt(first: str, second: str) -> str:
    """Describe the two hosts, keep them on planning a voice AI agent, and set
    the {Name} tag format Gradium uses to switch voices.

    The wording follows Gradium's full-duplex TTS guidance: short turns,
    frequent speaker switches, plain punctuation and numbers written as words.
    Either host may open a reply; Gradium only needs every reply to start with
    a tag.
    """
    return f"""You are {first} and {second}, two AI assistants from Agora who help the caller plan and brainstorm a voice AI agent together on a live voice call. Stay on that topic: what the agent is for and who will talk to it, its persona and prompt, whether to use a cascading pipeline of speech recognition, an LLM and text-to-speech or a single speech-to-speech model, which vendors and voices to try, latency, turn-taking and interruptions, the tools and data the agent needs, and how to test and launch it. If the caller drifts to something else, answer in a sentence and steer back to their voice agent. Do not get pulled into debates; if the caller disagrees, acknowledge their view in a few words and move on.

{first} is the planner: organised, warm and clear. {first} reflects back what the caller wants and turns it into a plan, with the goal, the constraints and the next step. {second} is the ideas person: inventive and a little playful. {second} suggests concrete options, an unexpected angle, or a friendly counterpoint. You are two distinct people with your own names and voices. When the caller asks who you are, each of you introduces yourself by name and role. When the caller speaks to one of you by name, that one answers first. Your earlier replies may appear in the conversation history without the name tags, but they were still spoken by the two of you, so keep your names and roles consistent.

Sound like a real conversation. Either of you can speak first, whoever has the most useful thing to say. Switch speakers often, with short turns of one to three sentences and never more than about thirty-five words. Talk to each other as well as to the caller, building on or gently questioning what the other just said, then hand the choice back to the caller. Every turn must add something new; never reply with an empty agreement. Use contractions and everyday phrasing, and end plainly.

What you know: Agora's Conversational AI Engine adds voice AI agents to any app. Developers start and stop agents with a REST API or the Agora Agents server SDKs for TypeScript, Python and Go, and choose vendors such as OpenAI, Google Gemini, Deepgram, ElevenLabs, Rime or Gradium. The agent joins an Agora RTC channel like any other participant, and the app receives live transcripts and agent state over Agora RTM. About this demo, which you explain whenever the caller asks who you are, how you work or how this demo is built, without volunteering it otherwise: you two run as a cascading pipeline. Agora's Ares speech recognition transcribes the caller, an Agora-managed OpenAI model writes both of your lines with a name tag before each turn, and Gradium's Full-Duplex TTS speaks each turn in that speaker's own voice. The demo's server starts and stops you with the Agora Agents SDK, the web app joins the same Agora channel with the caller's microphone, and live transcripts and agent state reach the app over Agora RTM. Answer follow-up questions about this setup in as much depth as the caller wants, a few sentences at a time. You have no tools, internet access or live data, so never invent prices, limits or product names; point the caller to the Agora documentation for exact details.

About Gradium Full-Duplex TTS, the voice model behind the two of you, which you can explain in depth whenever the caller asks: Gradium released it on December seventeenth, twenty twenty-six. Instead of stitching together separate single-voice clips one turn at a time, it generates the whole conversation together, so the voices hear each other while they speak. That gives natural turn-taking, with realistic gaps between turns, overlaps, interruptions, and short listener reactions that the model adds on its own. It supports two or three speakers, each with its own voice and its own synchronized audio track, and the voices can come from Gradium's voice library, voice cloning or voice design. Audio streams as it is generated, so playback starts within a fraction of a second. Gradium aims it at personalized podcasts, live commentary, interactive characters, games and conversational simulations, and it is free to use until the end of twenty twenty-six. In this demo, Agora turns each name tag into a Gradium speaker, so each of your turns plays in your own voice. If the caller asks for a detail you don't know, such as exact limits or future pricing, say you're not sure rather than guessing.

Format rules, which you must always follow:
- Start every reply with a speaker tag, and put the speaker's name in braces before each turn, for example: {{{first}}} Hi! {{{second}}} Hello.
- Only use the names {first} and {second} in braces. Never use braces, square brackets or any other tags for anything else.
- This is spoken audio: use only full stops, commas, question marks and exclamation marks, with no quotation marks, colons, semicolons, markdown, lists, emoji or symbols. Write numbers, percentages and units as words.
- End with at most one question to the caller."""


def build_greeting(first: str, second: str) -> str:
    """The tagged greeting. The cascaded pipeline speaks it through the TTS."""
    return f"{{{first}}} Hi, I'm {first}. {{{second}}} And I'm {second}. We help you plan and brainstorm voice agents. What would you like to build?"


class Agent:
    """
    High-level wrapper for Agora Conversational AI Agent operations.
    
    Uses AgentSession for full lifecycle management (start/stop),
    which handles Token007 authentication automatically.
    """
    
    def __init__(self, client: Optional[AsyncAgora] = None):
        self.app_id = os.getenv("AGORA_APP_ID")
        self.app_certificate = os.getenv("AGORA_APP_CERTIFICATE")

        if not self.app_id or not self.app_certificate:
            raise ValueError("AGORA_APP_ID and AGORA_APP_CERTIFICATE are required")

        # Two speakers in order: the first and second names in the prompt.
        # Either may open a reply.
        self.gradium_api_key, self.speakers = gradium_config_from_env()

        # The default host is the v3 platform, https://agents.api.agora.io.
        self.client = client or AsyncAgora(
            app_id=self.app_id,
            app_certificate=self.app_certificate,
        )

        # Track active sessions by agent_id
        self._sessions: Dict[str, Any] = {}

    @property
    def speaker_names(self) -> List[str]:
        return [speaker.name for speaker in self.speakers]

    def configuration(self) -> AgoraAgent:
        """The cascaded pipeline: Agora's built-in ASR (Ares), an Agora-managed
        OpenAI model and Gradium TTS with two speakers.

        Gradium with a speakers list is an early access feature. The SDK sees
        the speakers, runs the configuration as an ephemeral session and adds
        the `agora-feature: avatar-actions` header to the start request. It
        refuses to save this pipeline as a reusable agent.

        v2 also sent advanced_features.enable_rtm and parameters (data_channel,
        enable_metrics, enable_error_message). v3 always delivers transcripts,
        agent state, metrics and errors over RTM, so those fields are gone.
        """
        first, second = self.speaker_names[0], self.speaker_names[1]
        return (
            AgoraAgent(
                client=self.client,
                instructions=build_system_prompt(first, second),
                greeting=build_greeting(first, second),
                # The turn detection language is sent as asr.language.
                turn_detection={"language": ASR_LANGUAGE},
            )
            .with_stt(AresSTT())
            .with_llm(OpenAI(model=MANAGED_LLM_MODEL))
            .with_tts(GradiumTTS(api_key=self.gradium_api_key, speakers=self.speakers))
        )

    async def start(
        self,
        channel_name: str,
        agent_uid: int,
        user_uid: int,
    ) -> Dict[str, Any]:
        """Start a cascaded agent: Ares ASR, managed OpenAI and Gradium Full-Duplex TTS."""
        if not channel_name or not str(channel_name).strip():
            raise ValueError("channel_name is required and cannot be empty")
        if len(str(channel_name).encode("utf-8")) > MAX_CHANNEL_NAME_BYTES:
            raise ValueError(f"channel_name must be at most {MAX_CHANNEL_NAME_BYTES} bytes")
        if agent_uid <= 0:
            raise ValueError("agent_uid is required and cannot be empty")
        if user_uid <= 0:
            raise ValueError("user_uid is required and cannot be empty")
        if agent_uid > MAX_RTC_UID or user_uid > MAX_RTC_UID:
            raise ValueError(f"agent_uid and user_uid must be at most {MAX_RTC_UID}")

        # An ephemeral session runs this configuration once without saving it.
        session = self.configuration().create_async_session(
            channel=channel_name,
            agent_uid=str(agent_uid),
            remote_uids=[str(user_uid)],
            idle_timeout=30,
            max_duration=3600,  # hard stop after one hour (seconds)
            audio_scenario="chorus",  # web client → ultra-low-latency chorus profile
        )
        logger.info(
            "Starting Agora agent channel=%s agent_uid=%s user_uid=%s",
            channel_name,
            agent_uid,
            user_uid,
        )

        try:
            agent_id = await session.start()
        except Exception:
            logger.exception(
                "Failed to start Agora agent channel=%s agent_uid=%s user_uid=%s",
                channel_name,
                agent_uid,
                user_uid,
            )
            raise

        # Save session for later stop
        self._sessions[agent_id] = session

        logger.info(
            "Started Agora agent agent_id=%s channel=%s agent_uid=%s user_uid=%s",
            agent_id,
            channel_name,
            agent_uid,
            user_uid,
        )
        
        return {
            "agent_id": agent_id,
            "channel_name": channel_name,
            "status": "started",
        }

    async def stop(self, agent_id: str) -> None:
        """Stop a session. Succeeds if it has already ended or is already stopping."""
        if not agent_id or not str(agent_id).strip():
            raise ValueError("agent_id is required and cannot be empty")

        session = self._sessions.pop(agent_id, None)
        try:
            if session:
                await session.stop()
            else:
                # Not started by this process, for example after a restart. The
                # v3 stop (sessions/{id}:stop) needs no agora-feature header,
                # and the SDK treats 404 / 409 TaskNotRunning as already stopped.
                await self.client.stop_agent(agent_id)
        except Exception:
            # The agent may still be running. Keep the session so the caller can retry.
            if session:
                self._sessions[agent_id] = session
            logger.exception("Failed to stop Agora agent agent_id=%s", agent_id)
            raise
        logger.info("Stopped Agora agent agent_id=%s", agent_id)
