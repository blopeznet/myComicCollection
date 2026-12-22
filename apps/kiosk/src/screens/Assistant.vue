<script setup>
import { nextTick, onMounted, ref, watch } from "vue";
import Icon from "@mycollection/shared/Icon.vue";
import { search } from "@mycollection/shared/search";
import Bubble from "../components/Bubble.vue";
import Cover from "../components/Cover.vue";
import TopBar from "../components/TopBar.vue";
import { useAssistant } from "../composables/useAssistant";
import { useSpeech } from "../composables/useSpeech";

/* Asistente (bocadillos) */
const PROMPTS = ["Recomiéndame algo corto para esta noche", "¿Qué tengo de Frank Miller?", "Algo de superhéroes", "¿Qué colecciones me faltan por completar?"];

const PLACEHOLDER = window.matchMedia?.("(max-width: 500px)").matches ? "Pregunta…" : "Pregunta sobre tu colección…";
const props = defineProps({ cat: { type: Object, required: true }, go: { type: Object, required: true } });
const { messages, busy, ask } = useAssistant(props.cat, (q) => search(props.cat.index, q));
const text = ref("");
const log = ref(null);
const input = ref(null);
const { supported, listening, start: startSpeech } = useSpeech((t) => { text.value = ""; ask(t); });
watch([messages, busy], () => nextTick(() => log.value?.scrollTo?.({ top: log.value.scrollHeight })), { deep: true });
// En táctil no se enfoca: el teclado taparía las preguntas rápidas.
onMounted(() => { if (!window.matchMedia?.("(pointer: coarse)").matches) input.value?.focus(); });
function send(q = text.value) { ask(q); text.value = ""; }
</script>

<template>
  <section class="screen assistant" data-nav-root aria-label="Asistente">
    <TopBar title="Asistente" :on-back="go.pop" tone="green" />
    <div class="chips" role="group" aria-label="Preguntas rápidas">
      <button v-for="p in PROMPTS" :key="p" data-nav class="chip" @click="send(p)">{{ p }}</button>
    </div>
    <div ref="log" class="talk" role="log" aria-live="polite" aria-label="Conversación">
      <div v-for="(m, i) in messages" :key="i" :class="`talk__row talk__row--${m.from}`">
        <Bubble :tail="m.from === 'user' ? 'right' : 'left'" :class="m.from === 'user' ? 'bubble--user' : ''">
          <p>{{ m.text }}</p>
          <div v-if="m.items?.length > 0" class="talk__items">
            <button v-for="it in m.items" :key="it.id" data-nav class="mini" @click="go.open(it)"><Cover :item="it" size="thumb_path" /><span>{{ it._title }}</span></button>
          </div>
        </Bubble>
      </div>
      <div v-if="busy" class="talk__row"><Bubble class="bubble--typing" aria-label="Escribiendo"><span /><span /><span /></Bubble></div>
    </div>
    <form class="searchbar searchbar--chat" @submit.prevent="send()">
      <input ref="input" v-model="text" data-nav aria-label="Mensaje" :placeholder="PLACEHOLDER" autocomplete="off" />
      <button v-if="supported" type="button" data-nav :class="['searchbar__x', { 'is-on': listening }]" aria-label="Hablar" @click="startSpeech"><Icon name="mic" :size="22" /></button>
      <button data-nav class="btn" type="submit" :disabled="busy || !text.trim()"><Icon name="send" :size="18" /><span class="btn__word">Enviar</span></button>
    </form>
  </section>
</template>
