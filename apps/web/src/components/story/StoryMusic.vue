<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'

import { useGlobal } from '@/composables/globals'
import type { StoryFragment } from '@/types'
import { isMediaFragment, mediaContentUrl } from './fragmentUtils'
import { mediaElement } from './fragmentViewUtils'

const props = defineProps<{ cue: StoryFragment | null; ducked: boolean }>()
const { remapURL } = useGlobal()
const player = ref<HTMLAudioElement | null>(null)
const enabled = ref(false)
const failed = ref(false)
let attempt = 0

watch([player, () => props.ducked], ([audio, ducked]) => {
  if (audio) audio.volume = ducked ? 0.3 : 1
})

const track = computed(() => {
  const cue = props.cue
  if (!cue || !isMediaFragment(cue) || mediaElement(cue) !== 'audio') return null
  const url = mediaContentUrl(cue)
  if (!url) return null
  return {
    id: cue.rit_id ?? cue.uid,
    url: remapURL(url),
    loop: cue.staging_hints?.media_timing === 'loop',
  }
})

const play = async (audio: HTMLAudioElement) => {
  const requested = ++attempt
  failed.value = false
  try {
    await audio.play()
  } catch {
    if (requested === attempt) failed.value = true
  }
}

const stop = (audio: HTMLAudioElement) => {
  attempt++
  audio.pause()
  if (audio.hasAttribute('src')) {
    audio.removeAttribute('src')
    audio.load()
  }
}

watch([player, () => track.value?.id], ([audio]) => {
  if (!audio) return
  stop(audio)
  failed.value = false
  const cue = track.value
  if (!cue) return
  audio.loop = cue.loop
  if (enabled.value) {
    audio.src = cue.url
    void play(audio)
  }
})

const toggle = () => {
  const audio = player.value
  const cue = track.value
  if (!audio || !cue) return
  if (enabled.value && !failed.value) {
    enabled.value = false
    stop(audio)
    return
  }
  enabled.value = true
  audio.loop = cue.loop
  audio.src = cue.url
  void play(audio)
}

onBeforeUnmount(() => {
  if (player.value) stop(player.value)
})
</script>

<template>
  <audio ref="player" data-testid="story-music" preload="none" @error="failed = true" />
  <v-btn v-if="track" variant="text" size="small" @click="toggle">
    {{ failed ? 'Retry music' : enabled ? 'Disable music' : 'Enable music' }}
  </v-btn>
</template>
