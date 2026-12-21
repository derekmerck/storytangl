import { expect, test } from '@playwright/test'

import { choose, startWorld, watchErrors } from './witness'

test('background music plays, continues, changes and synchronizes on reload', async ({ page }) => {
  const errors = watchErrors(page)
  await startWorld(page, 'browser_music_probe', 'Browser Music Probe')
  const audio = page.getByTestId('story-music')
  const enable = page.getByRole('button', { name: 'Enable music' })
  const elapsed = () => audio.evaluate((element: HTMLAudioElement) => element.currentTime)

  await expect(page.locator('audio')).toHaveCount(1)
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
  await expect(page.locator('audio')).toHaveCount(1)
  await expect(audio).not.toHaveAttribute('src')
  await enable.click()
  await expect(audio).toHaveAttribute('src', /closing\.wav$/)
  await expect.poll(elapsed).toBeGreaterThan(0.25)
  await page.getByRole('button', { name: 'Disable music' }).click()
  await expect(audio).not.toHaveAttribute('src')
  expect(await audio.evaluate((element: HTMLAudioElement) => element.paused)).toBe(true)
  expect(errors).toEqual([])
})
