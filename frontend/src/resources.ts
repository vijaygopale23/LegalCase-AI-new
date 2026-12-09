import { useCallback, useEffect, useState } from 'react'
import { readableError } from './api'

export function useResource<T>(load: (signal: AbortSignal) => Promise<T>) {
  const [data, setData] = useState<T>()
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    load(controller.signal).then((result) => {
      if (!controller.signal.aborted) setData(result)
    }).catch((problem: unknown) => {
      if (!controller.signal.aborted) setError(readableError(problem))
    })
    return () => controller.abort()
  }, [load, attempt])

  const retry = useCallback(() => {
    setError('')
    setAttempt((current) => current + 1)
  }, [])

  return { data, setData, error, retry }
}
