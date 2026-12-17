import type { ActiveProvider } from '../store/practiceSlice'
import type { ProviderStatus } from '../types'

interface Props {
  provider: ActiveProvider | null
  status: ProviderStatus[]
}

function cloudNote(status: ProviderStatus[]): string | null {
  const cloud = status.filter((p) => !p.is_local)
  if (status.length > 0 && cloud.length === 0) return 'sin claves de nube'
  const waiting = cloud.filter((p) => p.cooldown_s > 0)
  if (cloud.length > 0 && waiting.length === cloud.length) {
    const soonest = Math.ceil(Math.min(...waiting.map((p) => p.cooldown_s)))
    return `nube en pausa, vuelve en ${soonest} s`
  }
  return null
}

export function ModeBadge({ provider, status }: Props) {
  const note = cloudNote(status)
  const local = provider ? provider.isLocal : status.length > 0 && status.every((p) => p.is_local)
  const label = local ? '💻 Local' : '☁️ Nube'
  return (
    <span className={`mode-badge ${local ? 'local' : 'cloud'}`} role="status">
      {label}
      {provider && <small> · {provider.name}</small>}
      {note && <small> · {note}</small>}
    </span>
  )
}
