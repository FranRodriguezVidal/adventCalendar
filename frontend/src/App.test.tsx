import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'

import App, { getCalendarCountdown, getDoorImageList, getDoorStyleValue, getNextPublicUnlock, getPublicCountdownTarget, hasDoorContent, isCalendarDayUnlocked, mergeGalleryImages, resolveCalendarAccessState } from './App'

describe('App routes', () => {
  it('renders the landing page', () => {
    render(
      <MemoryRouter initialEntries={['/']}>
        <App />
      </MemoryRouter>,
    )

    expect(screen.getByText(/Haz que tu calendario de Adviento/i)).toBeInTheDocument()
  })

  it('renders the admin page', async () => {
    render(
      <MemoryRouter initialEntries={['/admin']}>
        <App />
      </MemoryRouter>,
    )

    await waitFor(() => {
      expect(screen.getByText(/Panel de administración/i)).toBeInTheDocument()
    })
  })

  it('treats explicit public mode as public and otherwise keeps a saved protected password visible', () => {
    expect(resolveCalendarAccessState('ADV-ABC12345')).toEqual({
      password: 'ADV-ABC12345',
      isPublicWithoutCode: false,
    })

    expect(resolveCalendarAccessState('   ')).toEqual({
      password: '',
      isPublicWithoutCode: false,
    })

    expect(resolveCalendarAccessState('ADV-XYZ98765', true)).toEqual({
      password: 'ADV-XYZ98765',
      isPublicWithoutCode: true,
    })
  })

  it('keeps door background images separate from message gallery images', () => {
    expect(getDoorStyleValue('custom', 'https://example.com/door-bg.png')).toEqual(expect.objectContaining({
      backgroundImage: 'url(https://example.com/door-bg.png)',
    }))

    expect(getDoorImageList({
      door_image: 'https://example.com/door-bg.png',
      door_images: ['https://example.com/gallery-1.png', 'https://example.com/gallery-2.png'],
    })).toEqual([
      'https://example.com/gallery-1.png',
      'https://example.com/gallery-2.png',
    ])

    expect(getDoorImageList({ door_image: 'https://example.com/door-bg.png' })).toEqual([])
  })

  it('treats media and gallery metadata as valid door content so it does not disappear unexpectedly', () => {
    expect(hasDoorContent({
      content: '',
      metadata: {
        has_gallery: true,
        door_images: ['https://example.com/gallery-1.png'],
      },
    })).toBe(true)

    expect(hasDoorContent({
      content: '',
      metadata: {
        has_music: true,
        media_url: 'https://example.com/demo-song.mp3',
      },
    })).toBe(true)

    expect(hasDoorContent({
      content: '',
      metadata: {
        has_video: true,
        media_url: 'https://example.com/demo-video.mp4',
      },
    })).toBe(true)

    expect(hasDoorContent({
      content: '',
      metadata: {
        has_memory_game: true,
        memory_game_images: ['https://example.com/game-1.png', 'https://example.com/game-2.png', 'https://example.com/game-3.png', 'https://example.com/game-4.png', 'https://example.com/game-5.png', 'https://example.com/game-6.png'],
      },
    })).toBe(true)
  })

  it('caps memory-game uploads at six images and keeps the first six images', () => {
    expect(mergeGalleryImages(
      ['a', 'b', 'c', 'd', 'e'],
      ['f', 'g', 'h'],
      6,
    )).toEqual({
      images: ['a', 'b', 'c', 'd', 'e', 'f'],
      exceeded: true,
    })
  })

  it('calculates a public calendar countdown until the opening date', () => {
    const now = new Date('2025-11-30T10:00:00Z')

    expect(getCalendarCountdown('2025-12-01T00:00:00Z', now)).toEqual({
      totalSeconds: 50400,
      days: 0,
      hours: 14,
      minutes: 0,
      seconds: 0,
    })

    expect(getCalendarCountdown('2025-11-30T09:00:00Z', now)).toEqual({
      totalSeconds: 0,
      days: 0,
      hours: 0,
      minutes: 0,
      seconds: 0,
    })
  })

  it('uses the real calendar start date for the public countdown and falls back to December 1 when no date is set', () => {
    const fallbackStart = new Date(Date.UTC(new Date().getUTCFullYear(), 11, 1, 0, 0, 0)).toISOString()

    expect(getPublicCountdownTarget('2026-12-01T00:00:00', 'demo-ejemplo-publica')).toBe('2026-12-01T00:00:00')
    expect(getPublicCountdownTarget(null, 'demo-ejemplo-publica')).toBe(fallbackStart)
    expect(getPublicCountdownTarget('2026-12-01T00:00:00', 'demo-ejemplo-publica', true)).toBeNull()
    expect(getPublicCountdownTarget(null, 'demo-ejemplo-publica', true)).toBeNull()
    expect(getPublicCountdownTarget('2026-12-01T00:00:00', 'other-calendar')).toBe('2026-12-01T00:00:00')
  })

  it('does not force a day-2 demo unlock; the next unlock follows the real calendar schedule', () => {
    const now = new Date('2026-12-03T12:00:00Z')
    const nextUnlock = getNextPublicUnlock('2026-12-01T00:00:00Z', 24, now, 24)

    expect(nextUnlock).not.toBeNull()
    expect(nextUnlock?.dayNumber).toBe(4)
    expect(nextUnlock?.unlockAt.toISOString()).toBe('2026-12-04T00:00:00.000Z')
  })

  it('uses December 1 as the fallback public start date when the calendar has no explicit start_date', () => {
    const now = new Date('2026-12-02T12:00:00Z')

    expect(isCalendarDayUnlocked(1, null, 24, now)).toBe(true)
    expect(isCalendarDayUnlocked(2, null, 24, now)).toBe(true)
    expect(isCalendarDayUnlocked(3, null, 24, now)).toBe(false)
    expect(getNextPublicUnlock(null, 24, now, 24)?.dayNumber).toBe(3)
    expect(getNextPublicUnlock(null, 24, now, 24)?.unlockAt.toISOString()).toBe('2026-12-03T00:00:00.000Z')
  })

  it('unlocks each day at the matching midnight offset from the calendar start date', () => {
    expect(isCalendarDayUnlocked(1, '2026-12-01T00:00:00', 24, new Date('2026-12-01T00:00:00'))).toBe(true)
    expect(isCalendarDayUnlocked(2, '2026-12-01T00:00:00', 24, new Date('2026-12-01T23:59:59'))).toBe(false)
    expect(isCalendarDayUnlocked(2, '2026-12-01T00:00:00', 24, new Date('2026-12-02T00:00:00'))).toBe(true)
  })

  it('keeps the unlock timeline consistent for every day from 1 to 24', () => {
    const startDate = '2026-12-01T00:00:00Z'

    for (let day = 1; day <= 24; day += 1) {
      const unlockAt = new Date(new Date(startDate).getTime() + (day - 1) * 24 * 60 * 60 * 1000)
      const oneSecondBefore = new Date(unlockAt.getTime() - 1000)
      const oneSecondAfter = new Date(unlockAt.getTime() + 1000)

      expect(isCalendarDayUnlocked(day, startDate, 24, oneSecondBefore)).toBe(false)
      expect(isCalendarDayUnlocked(day, startDate, 24, unlockAt)).toBe(true)
      expect(isCalendarDayUnlocked(day, startDate, 24, oneSecondAfter)).toBe(true)
    }

    const afterLastDay = new Date(new Date(startDate).getTime() + 23 * 24 * 60 * 60 * 1000)
    expect(isCalendarDayUnlocked(24, startDate, 24, afterLastDay)).toBe(true)
    expect(isCalendarDayUnlocked(25, startDate, 24, afterLastDay)).toBe(false)
  })
})
