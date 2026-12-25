export async function api(method, path, body) {
  let res
  try {
    res = await fetch('/api/v1' + path, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : {},
      body: body ? JSON.stringify(body) : undefined,
      signal: AbortSignal.timeout(10000)
    })
  } catch {
    throw makeError("Can't reach the server. Check your connection and try again.", 0)
  }

  let reply
  try {
    reply = await res.json()
  } catch {
    throw makeError('The server is not answering right now. Try again in a moment.', res.status)
  }

  if (!res.ok) throw makeError(reply.error, res.status)
  return reply.data
}

function makeError(message, status) {
  const error = new Error(message)
  error.status = status
  return error
}
