export function SettingsModal({ onClose }: { onClose: () => void }) {
  return (
    <div role="dialog">
      <h2>Settings</h2>
      <label>Tracks <input placeholder="swe,backend" /></label>
      <label>Locations <input placeholder="Bengaluru,Remote India" /></label>
      <label>Maximum experience <input type="number" defaultValue={2} /></label>
      <button onClick={onClose}>Close</button>
    </div>
  );
}
