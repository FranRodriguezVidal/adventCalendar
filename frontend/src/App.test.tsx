import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'

import App, { getCalendarCountdown, getDoorImageList, getDoorStyleValue, getPublicCountdownTarget, hasDoorContent, isCalendarDayUnlocked, mergeGalleryImages, resolveCalendarAccessState } from './App'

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

  it('uses the real calendar start date for the public countdown and skips it in preview mode', () => {
    expect(getPublicCountdownTarget('2026-12-01T00:00:00', 'demo-ejemplo-publica')).toBe('2026-12-01T00:00:00')
    expect(getPublicCountdownTarget(null, 'demo-ejemplo-publica')).toBeNull()
    expect(getPublicCountdownTarget('2026-12-01T00:00:00', 'demo-ejemplo-publica', true)).toBeNull()
    expect(getPublicCountdownTarget(null, 'demo-ejemplo-publica', true)).toBeNull()
    expect(getPublicCountdownTarget('2026-12-01T00:00:00', 'other-calendar')).toBe('2026-12-01T00:00:00')
  })

  it('unlocks each day at the matching midnight offset from the calendar start date', () => {
    expect(isCalendarDayUnlocked(1, '2026-12-01T00:00:00', 24, new Date('2026-12-01T00:00:00'))).toBe(true)
    expect(isCalendarDayUnlocked(2, '2026-12-01T00:00:00', 24, new Date('2026-12-01T23:59:59'))).toBe(false)
    expect(isCalendarDayUnlocked(2, '2026-12-01T00:00:00', 24, new Date('2026-12-02T00:00:00'))).toBe(true)
  })
})
