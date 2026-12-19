import { CallView } from "@/features/call/CallView";
import { useCall } from "@/features/call/use-call";
import { StartView } from "@/features/start/StartView";
import { SummaryView } from "@/features/summary/SummaryView";

export function App() {
  const call = useCall();
  const { state } = call;

  if (state.phase === "start") {
    return (
      <StartView
        isStarting={call.isStarting}
        problem={call.problem}
        onTalk={() => void call.start(true)}
        onType={() => void call.start(false)}
      />
    );
  }

  if (state.phase !== "ended") {
    return <CallView call={call} />;
  }

  return <SummaryView state={state} onAgain={call.leave} />;
}
