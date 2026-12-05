export function OnboardingModal({ onClose }: { onClose: () => void }) {
  return (
    <div role="dialog">
      <h2>Onboarding</h2>
      <textarea placeholder="Paste resume text" />
      <button onClick={onClose}>Save Profile</button>
    </div>
  );
}
