<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'

const props = defineProps<{ clips: readonly string[] }>()
const emit = defineEmits<{ duck: [active: boolean] }>()
const player = ref<HTMLAudioElement | null>(null)
const enabled = ref(false)
let nextClip = 0
let attempt = 0

const stop = () => {
  ++attempt
  const audio = player.value
  if (audio?.hasAttribute('src')) {
    audio.pause()
    audio.removeAttribute('src')
    audio.load()
  }
  emit('duck', false)
}

const playNext = async () => {
  const audio = player.value
  const src = props.clips[nextClip++]
  if (!audio || src === undefined) {
    stop()
    return
  }
  const requested = ++attempt
  audio.src = src
  try {
    await audio.play()
    if (requested === attempt) emit('duck', true)
  } catch (error) {
    if (requested !== attempt) return
    if (error instanceof DOMException && error.name === 'NotAllowedError') {
      // A browser may revoke autoplay permission. Retry from a reader gesture.
      --nextClip
      enabled.value = false
      stop()
    } else {
      void playNext()
    }
  }
}

const ended = () => {
  if (player.value?.ended) void playNext()
}

const onError = () => {
  const audio = player.value
  if (audio?.error && audio.hasAttribute('src')) void playNext()
}

const toggle = () => {
  enabled.value = !enabled.value
  if (enabled.value) void playNext()
  else stop()
}

watch(() => props.clips, () => {
  stop()
  nextClip = 0
  if (enabled.value && props.clips.length) void playNext()
})

onBeforeUnmount(stop)
</script>

<template>
  <audio ref="player" data-testid="story-voice" preload="none" @ended="ended" @error="onError" />
  <v-btn v-if="clips.length || enabled" variant="text" size="small" @click="toggle">
    {{ enabled ? 'Disable voices' : 'Enable voices' }}
  </v-btn>
</template>
