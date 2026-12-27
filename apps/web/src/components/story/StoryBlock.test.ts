import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { createVuetify } from 'vuetify'
import * as components from 'vuetify/components'
import * as directives from 'vuetify/directives'

import StoryBlock from './StoryBlock.vue'
import StoryAction from './StoryAction.vue'
import { mediaContentUrl, mediaData } from './fragmentUtils'
import type { StoryFragment, StorySceneModel } from '@/types'

const vuetify = createVuetify({ components, directives })

const buildScene = (memberIds: string[]): StorySceneModel => ({
  key: 'scene-1',
  uid: 'scene-1',
  memberIds,
})

const mountBlock = (fragments: Record<string, StoryFragment>, memberIds: string[]) =>
  mount(StoryBlock, {
    props: {
      scene: buildScene(memberIds),
      fragments,
    },
    global: {
      plugins: [vuetify],
      components: {
        StoryAction,
      },
    },
  })

describe('StoryBlock', () => {
  it.each(['nested', 'flattened'])('keeps %s JSON media placeholders non-loadable', (shape) => {
    const content = {
      name: 'audio/theme.mp3',
      unresolved_reason: 'no_offers',
      resolution_meta: { alternatives: [{ scope: 'world', accepted: false }] },
    }
    const media = {
      uid: 'media',
      fragment_type: 'media' as const,
      content_format: 'json',
      media_role: 'music',
      ...(shape === 'nested' ? { content } : content),
    }
    const wrapper = mountBlock({ media }, ['media'])

    expect(mediaContentUrl(media)).toBeUndefined()
    expect(mediaData(media)).toBeUndefined()
    expect(wrapper.find('[data-testid="pending-media"]').exists()).toBe(true)
    expect(wrapper.find('audio, video, img').exists()).toBe(false)
    expect(wrapper.findComponent({ name: 'VImg' }).exists()).toBe(false)
    expect(wrapper.findComponent({ name: 'VParallax' }).exists()).toBe(false)
    wrapper.unmount()
  })

  beforeEach(() => {
    vi.stubEnv('VITE_DEBUG', 'false')
    vi.stubEnv('VITE_VERBOSE', 'false')
  })

  afterEach(() => {
    vi.unstubAllEnvs()
  })

  it('renders content fragments', () => {
    const fragments: Record<string, StoryFragment> = {
      content: {
        uid: 'content',
        fragment_type: 'content',
        content: 'You enter a dark room.',
      },
    }

    const wrapper = mountBlock(fragments, ['content'])

    expect(wrapper.text()).toContain('You enter a dark room.')
  })

  it('escapes HTML content in content fragments', () => {
    const fragments: Record<string, StoryFragment> = {
      content: {
        uid: 'content',
        fragment_type: 'content',
        content: '<p>Paragraph with <strong>bold</strong> text</p>',
        content_format: 'html',
      },
    }

    const wrapper = mountBlock(fragments, ['content'])

    expect(wrapper.text()).toContain('<p>Paragraph with <strong>bold</strong> text</p>')
    expect(wrapper.html()).not.toContain('<strong>bold</strong>')
  })

  it('renders media fragments using canonical content URLs', () => {
    const fragments: Record<string, StoryFragment> = {
      media: {
        uid: 'media',
        fragment_type: 'media',
        content: 'https://example.com/portrait.svg',
        content_format: 'url',
        media_type: 'vector',
        media_role: 'portrait_im',
        staging_hints: { media_shape: 'portrait' },
      },
    }

    const wrapper = mountBlock(fragments, ['media'])
    const img = wrapper.findComponent({ name: 'VImg' })

    expect(img.exists()).toBe(true)
    expect(img.props('src')).toBe('https://example.com/portrait.svg')
  })

  // The element comes from what a payload is (media_type), never from what it
  // is for (media_role): a role named like an image can carry audio.
  it.each([
    ['character_vox', 'audio', 'bark.wav', 'audio'],
    ['music', 'audio', 'theme.mp3', 'audio'],
    ['info_im', 'image', 'ledger.png', 'img'],
    ['portrait_im', 'vector', 'clerk.svg', 'img'],
    ['cutscene', 'video', 'intro.mp4', 'video'],
    ['narrative_im', 'other', 'scene.xyz', 'placeholder'],
    ['narrative_im', 'image', 'inn.pdi', 'placeholder'],
    ['avatar_im', 'image', 'aria.pdi', 'placeholder'],
    ['music', 'audio', 'theme.mid', 'placeholder'],
    ['music', 'audio', 'theme.midi', 'placeholder'],
  ])('renders %s %s media from %s as %s', (role, mediaType, file, element) => {
    const media = {
      uid: 'media',
      fragment_type: 'media' as const,
      content_format: 'url',
      url: `/media/world/w/${file}`,
      media_type: mediaType,
      media_format: file.slice(file.lastIndexOf('.') + 1),
      media_role: role,
    }
    const wrapper = mountBlock({ media }, ['media'])

    const images = wrapper.findAll('img').length + wrapper.findAllComponents({ name: 'VImg' }).length
    expect(images > 0).toBe(element === 'img')
    expect(wrapper.find('audio').exists()).toBe(element === 'audio')
    expect(wrapper.find('video').exists()).toBe(element === 'video')
    expect(wrapper.find('[data-testid="pending-media"]').exists()).toBe(element === 'placeholder')
  })

  it('leaves drawable backdrops and figures to the stage, and keeps the rest in the flow', () => {
    const image = (uid: string, role: string, url: string) => ({
      uid,
      fragment_type: 'media' as const,
      content_format: 'url',
      media_type: 'image',
      media_role: role,
      url,
    })
    const fragments: Record<string, StoryFragment> = {
      backdrop: image('backdrop', 'narrative_im', '/media/bg.png'),
      figure: image('figure', 'staged_im', '/media/fig.png'),
      portrait: image('portrait', 'dialog_im', '/media/face.png'),
      unresolved: image('unresolved', 'dialog_im', ''),
      plate: image('plate', 'map_im', '/media/map.png'),
    }

    const wrapper = mountBlock(fragments, Object.keys(fragments))
    const sources = wrapper
      .findAllComponents({ name: 'VImg' })
      .map((item) => String(item.props('src')))

    expect(sources).toEqual([expect.stringContaining('/media/map.png')])
    expect(wrapper.findAll('[data-testid="pending-media"]')).toHaveLength(1)
  })

  it('renders a standalone attributed line through the attribution path', () => {
    const fragments: Record<string, StoryFragment> = {
      line: {
        uid: 'line',
        fragment_type: 'attributed',
        who: 'the blonde girl',
        how: 'dialog',
        media: '',
        content: 'Hi, I am Rin.',
      },
    }

    const wrapper = mountBlock(fragments, ['line'])

    expect(wrapper.find('[data-testid="fragment-fallback"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="attributed-line"]').text()).toContain('the blonde girl')
    expect(wrapper.text()).toContain('Hi, I am Rin.')
    expect(wrapper.text()).not.toContain('attributed')
  })

  it('renders published presence prose and associated piece media', (): void => {
    const fragments: Record<string, StoryFragment> = {
      candidate: {
        uid: 'candidate',
        fragment_type: 'piece',
        piece_id: 'candidate-1',
        kind: 'candidate',
        content: 'Rowan Vale',
        properties: { look_description: 'with red hair' },
      },
      identity: {
        uid: 'identity',
        fragment_type: 'piece',
        piece_id: 'student-id',
        kind: 'document',
        content: 'Student ID',
      },
      card: {
        uid: 'card',
        fragment_type: 'media',
        content: 'https://example.com/student-id.svg',
        content_format: 'url',
        media_type: 'vector',
        media_role: 'credential_card',
      },
      relation: {
        uid: 'relation',
        fragment_type: 'group',
        group_type: 'piece_media',
        member_ids: ['identity', 'card'],
      },
    }

    const wrapper = mountBlock(fragments, ['candidate', 'relation'])
    const image = wrapper.findComponent({ name: 'VImg' })

    expect(wrapper.text()).toContain('Rowan Vale')
    expect(wrapper.text()).toContain('with red hair')
    expect(wrapper.find('.piece-media-group').exists()).toBe(true)
    expect(image.props('src')).toBe('https://example.com/student-id.svg')
  })

  it('renders a placeholder for media the service could not resolve', () => {
    // Pending is the absence of a source, not a format. The service sends this
    // shape while generation is still in flight.
    const fragments: Record<string, StoryFragment> = {
      media: {
        uid: 'media',
        fragment_type: 'media',
        content: 'gen:portrait',
        media_role: 'dialog_im',
      },
    }

    const wrapper = mountBlock(fragments, ['media'])

    expect(wrapper.find('[data-testid="pending-media"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('gen:portrait')
  })

  it('treats a blank media url as unresolved', () => {
    // A payload can arrive with an empty string where a source should be; that
    // is an absent source, not a resolved one.
    const fragments: Record<string, StoryFragment> = {
      media: {
        uid: 'media',
        fragment_type: 'media',
        content_format: 'url',
        media_type: 'image',
        url: '',
        media_role: 'dialog_im',
      },
    }

    const wrapper = mountBlock(fragments, ['media'])

    expect(wrapper.find('[data-testid="pending-media"]').exists()).toBe(true)
  })

  it('renders generated media once the service has dereferenced it', () => {
    // A resolved RIT arrives as an ordinary url payload, carrying rit_id so a
    // RIT-aware client could ask for another representation. Placeholdering it
    // because it began life as a RIT hid every generated image in the app.
    const fragments: Record<string, StoryFragment> = {
      media: {
        uid: 'media',
        fragment_type: 'media',
        content_format: 'url',
        media_type: 'image',
        url: '/media/story/abc/hero_portrait-1.png',
        rit_id: '2f1e5a90-0000-4000-8000-000000000000',
        media_role: 'portrait_im',
      },
    }

    const wrapper = mountBlock(fragments, ['media'])

    expect(wrapper.find('[data-testid="pending-media"]').exists()).toBe(false)
    const image = wrapper.findComponent({ name: 'VImg' })
    // A served media path is relative, so remapURL points it at the API host.
    expect(image.props('src')).toContain('/media/story/abc/hero_portrait-1.png')
  })

  it('renders dialog groups from attributed and media fragments', () => {
    const fragments: Record<string, StoryFragment> = {
      dialog: {
        uid: 'dialog',
        fragment_type: 'group',
        group_type: 'dialog',
        member_ids: ['line', 'avatar'],
      },
      line: {
        uid: 'line',
        fragment_type: 'attributed',
        who: 'Guard',
        how: 'stern',
        media: 'speech',
        content: 'Who goes there?',
      },
      avatar: {
        uid: 'avatar',
        fragment_type: 'media',
        content: 'https://example.com/avatar.svg',
        content_format: 'url',
        media_type: 'vector',
        media_role: 'avatar_im',
      },
    }

    const wrapper = mountBlock(fragments, ['dialog'])

    expect(wrapper.find('[data-testid="attributed-line"]').text()).toContain('Guard')
    expect(wrapper.text()).toContain('Who goes there?')
    expect(wrapper.find('.v-avatar').exists()).toBe(true)
  })

  it('renders kv fragments as scene status', () => {
    const fragments: Record<string, StoryFragment> = {
      kv: {
        uid: 'kv',
        fragment_type: 'kv',
        content: [
          { key: 'time', value: 'late' },
          { key: 'coin', value: 63 },
        ],
      },
    }

    const wrapper = mountBlock(fragments, ['kv'])

    expect(wrapper.text()).toContain('time')
    expect(wrapper.text()).toContain('63')
  })

  it('renders zone groups with piece labels and state', () => {
    const fragments: Record<string, StoryFragment> = {
      zone: {
        uid: 'zone',
        fragment_type: 'group',
        group_type: 'zone',
        zone_role: 'player_hand',
        member_ids: ['piece'],
        hints: { label_text: 'Traveler hand' },
      },
      piece: {
        uid: 'piece',
        fragment_type: 'piece',
        piece_id: 'rust-map-card',
        content: 'Rust map card',
        display_state: 'face_up',
      },
    }

    const wrapper = mountBlock(fragments, ['zone'])

    expect(wrapper.find('[data-testid="zone-fragment"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="piece-fragment"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('Traveler hand')
    expect(wrapper.text()).toContain('Rust map card')
    expect(wrapper.text()).toContain('face up')
  })

  it('renders empty zones without falling back to unknown group text', () => {
    const fragments: Record<string, StoryFragment> = {
      zone: {
        uid: 'zone',
        fragment_type: 'group',
        group_type: 'zone',
        zone_role: 'discard',
        member_ids: [],
      },
    }

    const wrapper = mountBlock(fragments, ['zone'])

    expect(wrapper.find('[data-testid="zone-fragment"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="empty-zone"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('discard')
    expect(wrapper.text()).toContain('Empty')
    expect(wrapper.find('[data-testid="fragment-fallback"]').exists()).toBe(false)
  })

  it('keeps fallback rendering for unsupported zone members', () => {
    const fragments: Record<string, StoryFragment> = {
      zone: {
        uid: 'zone',
        fragment_type: 'group',
        group_type: 'zone',
        member_ids: ['clock'],
        hints: { label_text: 'Countdown' },
      },
      clock: {
        uid: 'clock',
        fragment_type: 'clock',
        content: 'three ticks',
      },
    }

    const wrapper = mountBlock(fragments, ['zone'])

    expect(wrapper.find('[data-testid="zone-fragment"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="fragment-fallback"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('Countdown')
    expect(wrapper.text()).toContain('clock')
    expect(wrapper.text()).toContain('three ticks')
  })

  it('renders standalone piece fragments', () => {
    const fragments: Record<string, StoryFragment> = {
      piece: {
        uid: 'piece',
        fragment_type: 'piece',
        piece_id: 'lantern-piece',
        kind: 'tool',
        label: 'Brass lantern',
        display_state: 'ready',
      },
    }

    const wrapper = mountBlock(fragments, ['piece'])

    expect(wrapper.find('[data-testid="piece-fragment"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('Brass lantern')
    expect(wrapper.text()).toContain('ready')
  })

  it('renders unrealized pieces as offers with unavailable reasons', () => {
    const fragments: Record<string, StoryFragment> = {
      piece: {
        uid: 'piece',
        fragment_type: 'piece',
        piece_id: 'flamethrower',
        kind: 'weapon',
        realized: false,
        available: false,
        unavailable_reason: 'Out of stock',
        label: 'Flamethrower',
      },
    }

    const wrapper = mountBlock(fragments, ['piece'])

    expect(wrapper.find('[data-testid="piece-realized-state"]').text()).toBe('offer')
    expect(wrapper.find('[data-testid="piece-availability"]').text()).toBe('Out of stock')
  })

  it('renders roll fragments as structured outcomes', () => {
    const fragments: Record<string, StoryFragment> = {
      roll: {
        uid: 'roll',
        fragment_type: 'roll',
        label: 'Driving check',
        kind: 'dice',
        inputs: {
          dice: '2d6',
          rolled: [4, 5],
          modifier: 0,
          total: 9,
          target: 12,
        },
        outcome: 'fail',
        narrative: 'The wheel jerks under you.',
      },
    }

    const wrapper = mountBlock(fragments, ['roll'])

    expect(wrapper.find('[data-testid="roll-fragment"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('Driving check')
    expect(wrapper.text()).toContain('2d6: 4 + 5 = 9 vs 12')
    expect(wrapper.text()).toContain('fail')
    expect(wrapper.text()).toContain('The wheel jerks under you.')
  })

  it('treats retired interpretation fragments as unknown extensions', () => {
    const fragments: Record<string, StoryFragment> = {
      interpretation: {
        uid: 'interpretation',
        fragment_type: 'interpretation',
        result: 'blocked',
        text: 'climb to attic',
        message: 'The hatch is bolted from above.',
        blocked_reason: 'Locked - no obvious key.',
        hint: 'Find another way up.',
      },
    }

    const wrapper = mountBlock(fragments, ['interpretation'])

    expect(wrapper.find('[data-testid="fragment-fallback"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('interpretation')
  })

  it('renders choices and emits selected edge ids', async () => {
    const fragments: Record<string, StoryFragment> = {
      content: {
        uid: 'content',
        fragment_type: 'content',
        content: 'Choose:',
      },
      choice: {
        uid: 'choice',
        fragment_type: 'choice',
        edge_id: 'edge-1',
        text: 'Continue',
      },
    }

    const wrapper = mountBlock(fragments, ['content', 'choice'])
    const action = wrapper.findComponent(StoryAction)
    await action.vm.$emit('doAction', 'edge-1', undefined)

    expect(wrapper.text()).toContain('Continue')
    expect(wrapper.emitted('doAction')![0]).toEqual(['edge-1', undefined])
  })

  it('keeps a refused row visible while the following live choice retains its key', () => {
    const replacement = 'Mira would trade, but you do not have the doorknob.'
    const fragments: Record<string, StoryFragment> = {
      refused: {
        uid: 'refused',
        fragment_type: 'choice',
        edge_id: 'edge-refused',
        text: 'Trade the paperclip',
        available: false,
        unavailable_reason: 'not_holding',
        blockers: [
          { code: 'closed', message: 'The stall is shut.' },
          {
            code: 'not_holding',
            message: replacement,
            replaces_text: true,
          },
        ],
      },
      live: {
        uid: 'live',
        fragment_type: 'choice',
        edge_id: 'edge-live',
        text: 'Return to the road',
      },
    }

    const wrapper = mountBlock(fragments, ['refused', 'live'])
    const buttons = wrapper.findAll('button')
    const refusedButton = buttons[0]!
    const liveButton = buttons[1]!

    expect(buttons).toHaveLength(2)
    expect(refusedButton.text()).toContain('x')
    expect(wrapper.findAll('.choice-row')[0]!.attributes('data-hotkey')).toBeUndefined()
    expect(wrapper.text()).not.toContain('Trade the paperclip')
    expect(wrapper.text().split(replacement)).toHaveLength(2)
    expect(liveButton.text()).toContain('2')
    expect(wrapper.findAll('.choice-row')[1]!.attributes('data-hotkey')).toBe('2')

    window.dispatchEvent(new KeyboardEvent('keydown', { key: '1' }))
    expect(wrapper.emitted('doAction')).toBeUndefined()

    window.dispatchEvent(new KeyboardEvent('keydown', { key: '2' }))
    expect(wrapper.emitted('doAction')![0]).toEqual(['edge-live', undefined])
  })

  it('refuses a control panel it cannot draw, by click and by hotkey', async () => {
    const fragments: Record<string, StoryFragment> = {
      panel: {
        uid: 'panel',
        fragment_type: 'choice',
        edge_id: 'edge-panel',
        text: 'Hold the watch',
        available: true,
        accepts: { kind: 'settings' },
        ui_hints: { hotkey: 'h' },
      },
    }

    const wrapper = mountBlock(fragments, ['panel'])
    const button = wrapper.find('button.choice-button')

    expect((button.element as HTMLButtonElement).disabled).toBe(true)
    expect(wrapper.text()).toContain('Use the CLI.')

    await button.trigger('click')
    for (const key of ['h', '1']) {
      window.dispatchEvent(new KeyboardEvent('keydown', { key }))
    }
    expect(wrapper.emitted('doAction')).toBeUndefined()
  })

  it('suppresses choice hotkeys while a text control has focus', async () => {
    const fragments: Record<string, StoryFragment> = {
      choice: {
        uid: 'choice',
        fragment_type: 'choice',
        edge_id: 'edge-text',
        text: 'Name the trade',
        accepts: { kind: 'text' },
      },
    }

    const wrapper = mountBlock(fragments, ['choice'])
    const input = wrapper.find('input')
    await input.trigger('focus')

    window.dispatchEvent(new KeyboardEvent('keydown', { key: '1' }))

    expect(wrapper.emitted('doAction')).toBeUndefined()
  })

  it('focuses an available choice input before its payload can commit', async () => {
    const fragments: Record<string, StoryFragment> = {
      choice: {
        uid: 'choice',
        fragment_type: 'choice',
        edge_id: 'edge-text',
        text: 'Name the trade',
        available: true,
        accepts: { kind: 'text' },
      },
    }

    const wrapper = mountBlock(fragments, ['choice'])
    const input = wrapper.find('input')
    const focus = vi.spyOn(input.element, 'focus')
    await wrapper.vm.$nextTick()

    expect(wrapper.find('.choice-row').attributes('data-hotkey')).toBe('1')
    expect(wrapper.find('.choice-row').classes()).not.toContain('choice-row--locked')
    expect((wrapper.find('button.choice-button').element as HTMLButtonElement).disabled).toBe(true)

    window.dispatchEvent(new KeyboardEvent('keydown', { key: '1' }))

    expect(focus).toHaveBeenCalledOnce()
    expect(wrapper.emitted('doAction')).toBeUndefined()

    await input.trigger('keydown.enter')
    expect(wrapper.emitted('doAction')).toBeUndefined()

    await input.setValue('Brass doorknob')
    await input.trigger('keydown.enter')

    expect(wrapper.emitted('doAction')![0]).toEqual([
      'edge-text',
      { text: 'Brass doorknob' },
    ])
  })

  it('renders unknown fragments as fallbacks', () => {
    const fragments: Record<string, StoryFragment> = {
      weird: {
        uid: 'weird',
        fragment_type: 'future_widget',
        content: { value: 6 },
      },
    }

    const wrapper = mountBlock(fragments, ['weird'])

    expect(wrapper.find('[data-testid="fragment-fallback"]').exists()).toBe(true)
    expect(wrapper.text()).toContain('future_widget')
  })
})
