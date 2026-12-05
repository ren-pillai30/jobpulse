import { useEffect, useState } from "react";
import { fetchJobs } from "./api/client";
import { RoleCard } from "./components/RoleCard";
import { SettingsModal } from "./components/SettingsModal";
import { OnboardingModal } from "./components/OnboardingModal";
import type { Role } from "./types";

export default function App() {
  const [roles, setRoles] = useState<Role[]>([]);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [onboardingOpen, setOnboardingOpen] = useState(false);

  useEffect(() => {
    fetchJobs().then(setRoles).catch(() => setRoles([]));
  }, []);

  return (
    <main>
      <h1>JobPulse</h1>
      <button onClick={() => setOnboardingOpen(true)}>Onboarding</button>
      <button onClick={() => setSettingsOpen(true)}>Settings</button>
      {roles.map((role) => <RoleCard key={role.id} role={role} />)}
      {settingsOpen && <SettingsModal onClose={() => setSettingsOpen(false)} />}
      {onboardingOpen && <OnboardingModal onClose={() => setOnboardingOpen(false)} />}
    </main>
  );
}
