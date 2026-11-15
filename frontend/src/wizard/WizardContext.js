import { createContext, useContext } from "react";

// Holds the in-progress patient across all six wizard routes so Back never
// loses entered data. Values are only ever real API data or validated drafts.
export const WizardContext = createContext(null);

export function useWizard() {
  const value = useContext(WizardContext);
  if (!value) {
    throw new Error("useWizard must be used inside WizardProvider");
  }
  return value;
}
