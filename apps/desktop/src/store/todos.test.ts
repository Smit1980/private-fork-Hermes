import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { TodoItem } from '@/lib/todos'

import {
  $completedTodoSessionIds,
  $todosBySession,
  clearSessionTodoCompletion,
  clearSessionTodos,
  setSessionTodos
} from './todos'

const todo = (id: string, status: TodoItem['status']): TodoItem => ({ content: `task ${id}`, id, status })

describe('setSessionTodos finished-list auto-clear', () => {
  beforeEach(() => {
    vi.useFakeTimers()
  })

  afterEach(() => {
    clearSessionTodos('s1')
    clearSessionTodoCompletion('s1')
    vi.useRealTimers()
  })

  it('keeps an in-flight list indefinitely', () => {
    setSessionTodos('s1', [todo('a', 'completed'), todo('b', 'in_progress')])

    vi.advanceTimersByTime(60_000)

    expect($todosBySession.get().s1).toHaveLength(2)
  })

  it('drops the list shortly after every item completes', () => {
    setSessionTodos('s1', [todo('a', 'completed'), todo('b', 'cancelled')])

    expect($todosBySession.get().s1).toHaveLength(2)
    expect($completedTodoSessionIds.get()).toContain('s1')

    vi.advanceTimersByTime(5_000)

    expect($todosBySession.get().s1).toBeUndefined()
    expect($completedTodoSessionIds.get()).toContain('s1')
  })

  it('keeps the completion marker until it is explicitly viewed or cleared', () => {
    setSessionTodos('s1', [todo('a', 'completed')])

    expect($completedTodoSessionIds.get()).toContain('s1')

    vi.advanceTimersByTime(60_000)

    expect($completedTodoSessionIds.get()).toContain('s1')

    clearSessionTodoCompletion('s1')

    expect($completedTodoSessionIds.get()).not.toContain('s1')
  })

  it('cancels the pending clear when a new active list arrives', () => {
    setSessionTodos('s1', [todo('a', 'completed')])
    vi.advanceTimersByTime(2_000)

    // The next turn starts a fresh plan before the linger expires.
    setSessionTodos('s1', [todo('a', 'completed'), todo('b', 'pending')])
    vi.advanceTimersByTime(60_000)

    expect($todosBySession.get().s1).toHaveLength(2)
    expect($completedTodoSessionIds.get()).not.toContain('s1')
  })

  it('does not mark a session completed when everything was cancelled', () => {
    setSessionTodos('s1', [todo('a', 'cancelled'), todo('b', 'cancelled')])

    expect($completedTodoSessionIds.get()).not.toContain('s1')
  })
})
