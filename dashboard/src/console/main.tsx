// Point d'entrée de la console d'exploitation (console.html), servie seulement par le
// serveur de développement : `npm run console`.
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "../styles.css";
import "./console.css";
import { ConsoleApp } from "./ConsoleApp";
import { httpPost } from "./dagster";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ConsoleApp post={httpPost()} />
  </StrictMode>,
);
