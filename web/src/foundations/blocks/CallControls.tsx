import { Button } from "../button";

interface CallControlsProps {
  labels: { mute: string; type: string; end: string };
  hasMicrophone: boolean;
  isMuted: boolean;
  isTyping: boolean;
  onMute: () => void;
  onType: () => void;
  onEnd: () => void;
}

export function CallControls({
  labels,
  hasMicrophone,
  isMuted,
  isTyping,
  onMute,
  onType,
  onEnd,
}: CallControlsProps) {
  return (
    <div className="flex gap-2.5 *:flex-1">
      {hasMicrophone && (
        <Button isPressed={isMuted} onClick={onMute}>
          {labels.mute}
        </Button>
      )}

      {hasMicrophone && (
        <Button isPressed={isTyping} onClick={onType}>
          {labels.type}
        </Button>
      )}

      <Button look="primary" onClick={onEnd}>
        {labels.end}
      </Button>
    </div>
  );
}
