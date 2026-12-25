import { Switch } from "@/components/ui/switch"
import { useDeveloperMode } from "@/hooks/useDeveloperMode"

const DeveloperSettings = () => {
  const { enabled, setEnabled } = useDeveloperMode()

  return (
    <div className="max-w-md mt-4 flex items-center justify-between gap-4 rounded-lg border p-4">
      <div>
        <h3 className="font-semibold">Developer mode</h3>
        <p className="mt-1 text-sm text-muted-foreground">
          Shows each agent's raw schedule, config and autonomy settings, its raw
          run output, and the dry run/live switch. Off by default to keep the
          Agents screens simple. Stored on this device only.
        </p>
      </div>
      <Switch
        checked={enabled}
        onCheckedChange={setEnabled}
        aria-label="Developer mode"
      />
    </div>
  )
}

export default DeveloperSettings
