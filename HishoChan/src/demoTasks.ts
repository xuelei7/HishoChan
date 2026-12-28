import type { Task, TaskFields } from './useWalk'

export const morningId = 101

export function demoTasks(day: string): Task[] {
  const walk: Task = {
    task_id: morningId, title: 'きなこちゃんの散歩', planned_on: day, start_time: '08:00',
    duration_min: 30, deadline_at: null, status: 'open', icon: 'paw'
  }
  return [
    walk,
    {
      task_id: 102, title: 'アプリ開発', planned_on: day, start_time: '10:00',
      duration_min: 90, deadline_at: null, status: 'open', icon: 'code'
    },
    { ...walk, task_id: 103, start_time: '17:00' },
    {
      task_id: 104, title: 'オンライン面接', planned_on: day, start_time: '13:00',
      duration_min: 60, deadline_at: null, status: 'open', icon: 'video', notice_time: '12:45'
    }
  ]
}

export function laundry(day: string): TaskFields {
  return {
    title: '洗濯', planned_on: day, start_time: '09:30',
    duration_min: 20, deadline_at: null, icon: 'laundry'
  }
}
