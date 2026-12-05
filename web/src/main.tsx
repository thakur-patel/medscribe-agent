import { createRoot } from "react-dom/client";
import App from "./App";
import "./styles.css";

// No StrictMode: it would run effects twice in dev and start two workflow runs.
createRoot(document.getElementById("root")!).render(<App />);
