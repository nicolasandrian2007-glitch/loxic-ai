import AiPage from "./AiPage";
import ProjectList from "./ProjectList";
import ProjectView from "./ProjectView";
import Shell from "./Shell";
import { useHealth } from "./useHealth";
import { useAiPage, useProjectId } from "./useRoute";

export default function App() {
  const connection = useHealth();
  const projectId = useProjectId();
  const aiPage = useAiPage();

  // Mounting only once connected also reloads the data after a reconnect.
  if (connection.state === "online" && projectId !== null) {
    return <ProjectView key={projectId} projectId={projectId} connection={connection} />;
  }
  return (
    <Shell connection={connection} page={aiPage ? "ai" : "projects"}>
      {connection.state === "offline" && (
        <p role="alert" className="text-bad">
          Backend tidak merespons. Tutup aplikasi, lalu jalankan kembali start.bat.
        </p>
      )}
      {connection.state === "online" && (aiPage ? <AiPage /> : <ProjectList />)}
    </Shell>
  );
}
