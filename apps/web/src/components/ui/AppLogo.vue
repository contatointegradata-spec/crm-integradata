<script setup>
/**
 * Marca da Integradata: infinito (fita) em preto, cinza e branco.
 * Desenhado em SVG para ficar nítido em qualquer tamanho. Para usar o arquivo oficial,
 * troque o conteúdo do <svg> (e o public/favicon.svg) pelo vetor da marca.
 */
import { useId } from 'vue'

defineProps({
  /** tamanho em px do quadrado */
  size: { type: Number, default: 32 },
})

const id = useId()
</script>

<template>
  <svg
    :width="size"
    :height="size"
    viewBox="0 0 64 64"
    role="img"
    aria-label="Integradata"
    class="shrink-0"
  >
    <defs>
      <linearGradient :id="`${id}-bg`" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stop-color="#27272A" />
        <stop offset="1" stop-color="#09090B" />
      </linearGradient>
      <!-- fita: cinza escuro à esquerda, branco à direita -->
      <linearGradient :id="`${id}-ribbon`" x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stop-color="#71717A" />
        <stop offset="0.45" stop-color="#D4D4D8" />
        <stop offset="1" stop-color="#FFFFFF" />
      </linearGradient>
    </defs>
    <rect width="64" height="64" rx="16" :fill="`url(#${id}-bg)`" />
    <!-- infinito (lemniscata) -->
    <path
      d="M32 32 C 26 22, 13 21, 12.5 32 C 13 43, 26 42, 32 32 C 38 22, 51 21, 51.5 32 C 51 43, 38 42, 32 32 Z"
      fill="none"
      :stroke="`url(#${id}-ribbon)`"
      stroke-width="6.5"
      stroke-linejoin="round"
    />
    <!-- brilho fino, dá o efeito de fita -->
    <path
      d="M32 32 C 26 22, 13 21, 12.5 32 C 13 43, 26 42, 32 32 C 38 22, 51 21, 51.5 32 C 51 43, 38 42, 32 32 Z"
      fill="none"
      stroke="#FFFFFF"
      stroke-opacity="0.55"
      stroke-width="1.2"
    />
  </svg>
</template>
