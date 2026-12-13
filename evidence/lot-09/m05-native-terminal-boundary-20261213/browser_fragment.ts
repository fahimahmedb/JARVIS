const TICKET_SOCKETS = {
  '/api/audio/speak-stream': 'speak-stream',
  '/api/audio/transcribe-stream': 'transcribe-stream',
  '/api/host-terminal': 'host-terminal',
  '/api/ws': 'gateway'
} as const

export type TicketSocketPath = keyof typeof TICKET_SOCKETS
export type AudioSocketPath = '/api/audio/speak-stream' | '/api/audio/transcribe-stream'

/**
 * Socket *path*'s URL for one dial, carrying a ticket minted for it alone; a failed mint is the
 * reason to show. The gateway socket's mint also checks *profile*, and its `native_dial` makes the
 * client speak the gateway's canonical contract and move the ticket into the socket's subprotocol.
 */
export interface TicketedWebsocketUrlOptions {
  signal?: AbortSignal
  timeoutMs?: number
}

export async function ticketedWebsocketUrl(
  bootstrap: BrowserBootstrap,
  path: TicketSocketPath,
  profile?: null | string,
  options?: TicketedWebsocketUrlOptions
): Promise<string> {
  const gateway = path === '/api/ws'

  const result = await browserApi<null | { ticket?: string }>(
    bootstrap,
    {
      method: 'POST',
      path: `/api/webapp/socket-ticket?socket=${TICKET_SOCKETS[path]}`,
      profile: gateway ? profile : undefined,
      timeoutMs: options?.timeoutMs
    },
    options?.signal ? { signal: options.signal } : undefined
  )

  const ticket = String(result?.ticket || '').trim()

  if (!ticket) {
    throw new Error(`Hermes did not return a ticket for ${path}`)
  }

  if (!gateway) {
    return websocketUrl(bootstrap.basePath, path, { ticket }, profile)
  }

  const url = new URL(gatewaySocketUrl(bootstrap, profile))
  url.searchParams.set('ticket', ticket)

  return url.toString()
}

/** The credential-free canonical socket URL a browser connection descriptor reports. */
export function gatewaySocketUrl(bootstrap: BrowserBootstrap, profile?: null | string): string {
  const url = new URL(websocketUrl(bootstrap.basePath, '/api/ws', {}, profile))
  url.searchParams.set('native_dial', BROWSER_NATIVE_DIAL)

  return url.toString()
}
