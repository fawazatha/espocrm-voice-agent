import { useCallback, useReducer, useRef, useState } from "react";

import { Microphone, MicrophoneError } from "@/audio/microphone";
import type { MicrophoneProblem } from "@/audio/microphone";
import { SpeechPlayer } from "@/audio/speech-player";
import { CallConnection, PictureFeed } from "@/connection/call-connection";
import type { VoiceLevels } from "@/foundations/blocks";
import { callReducer, NO_CALL } from "@/shared/call-state.ts";
import { pictureWidth } from "@/shared/picture.ts";
import type { ServerEvent } from "@/shared/events.ts";
import type { SpeechProgress } from "@/shared/spoken.ts";

const SILENCE: SpeechProgress = { playedSeconds: 0, receivedSeconds: 0, isAllReceived: false };

interface OpenCall {
  context: AudioContext;
  player: SpeechPlayer;
  connection: CallConnection;
  microphone: Microphone | null;
  isLive: boolean;
}

export function useCall() {
  const [state, dispatch] = useReducer(callReducer, NO_CALL);
  const [problem, setProblem] = useState<MicrophoneProblem | null>(null);
  const [isStarting, setIsStarting] = useState(false);
  const [hasMicrophone, setHasMicrophone] = useState(false);
  const [isMuted, setIsMuted] = useState(false);
  const [pictures, setPictures] = useState(() => new PictureFeed());
  const open = useRef<OpenCall | null>(null);
  const isLineComing = useRef(false);

  const close = useCallback(() => {
    const call = open.current;
    open.current = null;
    if (call) {
      call.microphone?.close();
      call.player.stop();
      call.connection.close();
      void call.context.close();
    }
  }, []);

  const handleEvent = useCallback(
    (event: ServerEvent) => {
      const player = open.current?.player;
      if (event.type === "status" && open.current) {
        open.current.isLive = event.status === "live";
      }

      if (event.type === "line" && event.speaker === "agent" && !event.cut_off) {
        isLineComing.current = true;
        player?.reset();
      } else if (event.type === "speech_start") {
        // Short fillers such as "One moment." have no line. The one before them is complete.
        if (!isLineComing.current) {
          dispatch({ type: "said" });
        }

        isLineComing.current = false;
        player?.start(event.clip);
      } else if (event.type === "speech_end") {
        player?.end(event.clip);
      } else if (event.type === "speech_stop") {
        player?.stop();
      }

      dispatch({ type: "server", event, at: Date.now() });
      if (event.type === "ended") {
        close();
      }
    },
    [close],
  );

  // Opening the CRM can take seconds. Sound from that wait would reach the
  // agent first and make it answer that much late.
  const sendAudio = useCallback((chunk: ArrayBuffer) => {
    if (open.current?.isLive) {
      open.current.connection.sendAudio(chunk);
    }
  }, []);

  const start = useCallback(
    async (withMicrophone: boolean) => {
      setIsStarting(true);
      setProblem(null);
      // Browsers only allow sound that starts from a click, so this comes before any waiting.
      const context = new AudioContext();
      void context.resume();
      try {
        const microphone = withMicrophone ? await Microphone.open(context, sendAudio) : null;
        const feed = new PictureFeed();
        setPictures(feed);
        setHasMicrophone(withMicrophone);
        setIsMuted(false);
        dispatch({ type: "begin" });
        const player = new SpeechPlayer(context, (clip) => {
          open.current?.connection.send({ type: "played", clip });
          dispatch({ type: "said" });
        });
        const connection = new CallConnection(
          {
            type: "start",
            microphone: withMicrophone,
            picture_width: pictureWidth(
              window.innerWidth,
              window.innerHeight,
              window.devicePixelRatio,
            ),
          },
          {
            onEvent: handleEvent,
            onSpeech: (pcm) => player.push(pcm),
            onPicture: (picture) => feed.show(picture),
          },
        );
        open.current = { context, player, connection, microphone, isLive: false };
      } catch (error) {
        void context.close();
        if (!(error instanceof MicrophoneError)) {
          throw error;
        }

        setProblem(error.problem);
      } finally {
        setIsStarting(false);
      }
    },
    [handleEvent, sendAudio],
  );

  // The server closes the call and answers with its reason. A dead connection
  // cannot answer, so the page does not wait for it.
  const end = useCallback(() => {
    open.current?.connection.send({ type: "end" });
    handleEvent({ type: "ended", reason: "caller" });
  }, [handleEvent]);

  const leave = useCallback(() => dispatch({ type: "leave" }), []);

  const sendTyped = useCallback((text: string) => {
    open.current?.connection.send({ type: "typed", text });
  }, []);

  const toggleMute = useCallback(() => {
    open.current?.microphone?.setMuted(!isMuted);
    setIsMuted(!isMuted);
  }, [isMuted]);

  const readLevels = useCallback(
    (): VoiceLevels => ({
      caller: open.current?.microphone?.level() ?? 0,
      agent: open.current?.player.level() ?? 0,
    }),
    [],
  );

  const readProgress = useCallback(() => open.current?.player.progress() ?? SILENCE, []);

  return {
    state,
    problem,
    isStarting,
    hasMicrophone,
    isMuted,
    pictures,
    start,
    end,
    leave,
    sendTyped,
    toggleMute,
    readLevels,
    readProgress,
  };
}

export type CurrentCall = ReturnType<typeof useCall>;
