import { i18n } from './i18n'
import { sdk } from './sdk'
import { voicestudioId, voicestudioVersionRange } from './utils'

// VoiceStudio is optional: HyperFrames works without it. When it is installed
// the agent API gains the voicestudio_* tools (see main.ts). `running` so
// StartOS tells the owner when VoiceStudio is stopped. It is always enabled,
// as the requirement was always published before SDK 5.
const voicestudio = sdk.Dependency.optional(voicestudioId, {
  description: i18n(
    'Optional. Lets agents narrate, transcribe, clone voices and dub video with VoiceStudio, saving the audio straight into HyperFrames projects.',
  ),
  metadata: {
    title: 'VoiceStudio',
    icon: 'https://raw.githubusercontent.com/debpalash/VoiceStudio/main/docs/logo.svg',
  },
  versionRange: voicestudioVersionRange,
  kind: 'running',
  healthChecks: [],
  enabled: async () => true,
})

export const dependencies = sdk.Dependencies.of().addDependency(voicestudio)
