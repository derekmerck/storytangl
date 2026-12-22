import { expect, test } from '@playwright/test'

import { choose, startWorld, watchErrors } from './witness'

test('background music plays, continues, changes and synchronizes on reload', async ({ page }) => {
  const errors = watchErrors(page)
  await startWorld(page, 'browser_music_probe', 'Browser Music Probe')
  const audio = page.getByTestId('story-music')
  const enable = page.getByRole('button', { name: 'Enable music' })
  const elapsed = () => audio.evaluate((element: HTMLAudioElement) => element.currentTime)

  await expect(page.locator('audio:not([data-testid=story-voice])')).toHaveCount(1)
  await expect(audio).not.toHaveAttribute('src')
  await enable.click()
  await expect(audio).toHaveAttribute('src', /opening\.wav$/)
  await expect.poll(elapsed).toBeGreaterThan(0.25)
  await audio.evaluate((element: HTMLAudioElement) => {
    element.addEventListener('loadstart', () => { element.dataset.reloaded = 'true' }, { once: true })
  })
  await choose(page, 'Keep listening')
  await expect(audio).toHaveAttribute('src', /opening\.wav$/)
  await expect(page.getByText('The same tune continues.')).toBeVisible()
  await expect(audio).not.toHaveAttribute('data-reloaded', 'true')
  expect(await audio.evaluate((element: HTMLAudioElement) => element.paused)).toBe(false)
  await choose(page, 'Change the tune')
  await expect(audio).toHaveAttribute('src', /closing\.wav$/)
  await expect.poll(elapsed).toBeGreaterThan(0.25)

  await page.reload()
  await expect(enable).toBeVisible()
  await expect(page.locator('audio:not([data-testid=story-voice])')).toHaveCount(1)
  await expect(audio).not.toHaveAttribute('src')
  await enable.click()
  await expect(audio).toHaveAttribute('src', /closing\.wav$/)
  await expect.poll(elapsed).toBeGreaterThan(0.25)
  await page.getByRole('button', { name: 'Disable music' }).click()
  await expect(audio).not.toHaveAttribute('src')
  expect(await audio.evaluate((element: HTMLAudioElement) => element.paused)).toBe(true)
  expect(errors).toEqual([])
})

test('barks play in order, duck music and clear on advance or reload', async ({ page }) => {
  const errors = watchErrors(page)
  await startWorld(page, 'browser_music_probe', 'Browser Music Probe')
  const music = page.getByTestId('story-music')
  const voice = page.getByTestId('story-voice')
  const volume = () => music.evaluate((audio: HTMLAudioElement) => audio.volume)

  await page.getByRole('button', { name: 'Enable music' }).click()
  await choose(page, 'Keep listening')
  await expect(voice).not.toHaveAttribute('src')
  await expect(page.locator('audio')).toHaveCount(2)
  await page.getByRole('button', { name: 'Enable voices' }).click()
  await expect(voice).toHaveAttribute('src', /call\.wav$/)
  await expect.poll(volume).toBeCloseTo(0.3)
  await expect(voice).toHaveAttribute('src', /response\.wav$/)
  expect(await volume()).toBeCloseTo(0.3)
  await expect(voice).not.toHaveAttribute('src')
  await expect.poll(volume).toBe(1)

  // A later occurrence of the same recording is a fresh cue.
  await choose(page, 'Hear them again')
  await expect(voice).toHaveAttribute('src', /call\.wav$/)
  await expect.poll(volume).toBeCloseTo(0.3)
  // Historical choices still show their labels. Take the numbered live choice.
  await choose(page, '2 Change the tune')
  await expect(voice).not.toHaveAttribute('src')
  await expect.poll(volume).toBe(1)

  await page.reload()
  await expect(page.getByText('A new tune begins.')).toBeVisible()
  await expect(voice).not.toHaveAttribute('src')
  await expect(page.getByRole('button', { name: 'Enable voices' })).toHaveCount(0)
  await expect(page.locator('audio')).toHaveCount(2)
  expect(errors).toEqual([])
})

test('an undecodable bark leaves the remaining cue and choices usable', async ({ page }) => {
  await page.route('**/call.wav', (route) =>
    route.fulfill({ contentType: 'audio/wav', body: 'Invalid WAV' })
  )
  await startWorld(page, 'browser_music_probe', 'Browser Music Probe')
  await choose(page, 'Keep listening')
  const voice = page.getByTestId('story-voice')
  await page.getByRole('button', { name: 'Enable voices' }).click()
  await expect(voice).toHaveAttribute('src', /response\.wav$/)
  await expect.poll(() => voice.evaluate((audio: HTMLAudioElement) => audio.currentTime))
    .toBeGreaterThan(0.1)
  await choose(page, 'Change the tune')
  await expect(voice).not.toHaveAttribute('src')
})
