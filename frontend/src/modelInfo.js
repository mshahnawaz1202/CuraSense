import { createContext, useContext } from "react";

// Populated once by AppShell from GET /health. `version` is the concrete model
// artifact folder (e.g. v0.1.0), never a hard-coded mock version.
export const ModelInfoContext = createContext({ version: null, phase: null });

export function useModelInfo() {
  return useContext(ModelInfoContext);
}
