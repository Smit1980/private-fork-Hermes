import { atom } from 'nanostores'

import type { TodoItem } from '@/lib/todos'

/**
 * Live todo list per runtime session, rendered by the composer status stack
 * (the inline transcript panel is gone). Fed from two places:
 *
 * - live `todo` tool events (use-message-stream)
 * - stored-session hydration (desktop-controller) — but only when the list is
 *   still in flight, so reopening an old chat doesn't pin its finished plan
 *   above the composer forever.
 */
export const $todosBySession = atom<Record<string, TodoItem[]>>({})
export const $completedTodoSessionIds = atom<string[]>([])

export const todoListActive = (todos: readonly TodoItem[]) =>
  todos.some(t => t.status === 'pending' || t.status === 'in_progress')

export const todoListCompleted = (todos: readonly TodoItem[]) =>
  todos.length > 0 && !todoListActive(todos) && todos.some(t => t.status === 'completed')

// Once a list finishes (every item completed/cancelled), the final state
// lingers just long enough to see the last checkmark land, then the group
// drops out of the stack on its own.
const FINISHED_LINGER_MS = 4_000
const clearTimers = new Map<string, ReturnType<typeof setTimeout>>()

function cancelScheduledClear(sid: string) {
  const timer = clearTimers.get(sid)

  if (timer !== undefined) {
    clearTimeout(timer)
    clearTimers.delete(sid)
  }
}

function setCompletedSessionFlag(sid: string, on: boolean) {
  const current = $completedTodoSessionIds.get()
  const present = current.includes(sid)

  if (on) {
    if (!present) {
      $completedTodoSessionIds.set([...current, sid])
    }
  } else if (present) {
    $completedTodoSessionIds.set(current.filter(id => id !== sid))
  }
}

export function clearSessionTodoCompletion(sid: string) {
  setCompletedSessionFlag(sid, false)
}

export function setSessionTodos(sid: string, todos: TodoItem[]) {
  if (!sid) {
    return
  }

  cancelScheduledClear(sid)
  $todosBySession.set({ ...$todosBySession.get(), [sid]: todos })

  if (todoListCompleted(todos)) {
    setCompletedSessionFlag(sid, true)
  } else {
    clearSessionTodoCompletion(sid)
  }

  if (!todoListActive(todos)) {
    clearTimers.set(
      sid,
      setTimeout(() => {
        clearTimers.delete(sid)
        clearSessionTodos(sid)
      }, FINISHED_LINGER_MS)
    )
  }
}

export function clearSessionTodos(sid: string) {
  cancelScheduledClear(sid)

  const map = $todosBySession.get()

  if (!(sid in map)) {
    return
  }

  const { [sid]: _drop, ...rest } = map
  $todosBySession.set(rest)
}
