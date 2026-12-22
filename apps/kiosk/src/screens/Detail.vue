<script setup>
import { computed, onMounted, ref } from "vue";
import Icon from "@mycollection/shared/Icon.vue";
import SecureImg from "../components/SecureImg.vue";
import Bubble from "../components/Bubble.vue";
import Caption from "../components/Caption.vue";
import Cover from "../components/Cover.vue";
import HintBar from "../components/HintBar.vue";
import Lightbox from "../components/Lightbox.vue";
import TopBar from "../components/TopBar.vue";
import { queryFor } from "../lib";

/* Ficha de un cómic */
const props = defineProps({ item: { type: Object, required: true }, go: { type: Object, required: true } });
const lightbox = ref(null);
const issues = computed(() => props.item.issue_covers.filter((i) => i.local_path || i.cover_url));
const pct = computed(() => Math.round(Math.min(props.item._progress ?? 1, 1) * 100));
const root = ref(null);
// Primer autor si hay; si no, "Más como este".
onMounted(() => root.value?.querySelector(".sfx__btn, .actions [data-nav]")?.focus({ preventScroll: true }));
const issueLabel = (ic, n) => [ic.issue_number, ic.issue_title].filter(Boolean).join(" ") || `Número ${n + 1}`;
const similar = () => props.go.push({ screen: "shelf", title: `Como «${props.item._title}»`, similarTo: props.item.id });
</script>

<template>
  <section ref="root" class="screen detail" data-nav-root :aria-label="item._title">
    <TopBar title="Ficha" :on-back="go.pop" tone="purple" />
    <div class="detail__body">
      <div class="detail__cover"><Cover :item="item" size="large_path" /></div>
      <div class="detail__info">
        <Caption tone="yellow" :tilt="-1">{{ item._title }}</Caption>
        <button v-if="item.publisher" data-nav class="caption caption--blue caption--btn" @click="go.push({ screen: 'shelf', title: item.publisher, query: queryFor.publisher(item.publisher) })">{{ item.publisher }}</button>
        <p class="detail__meta">
          <span v-if="item.is_single_volume" class="tag">Tomo único</span>
          <span v-if="item.format_edition || item.format_hint" class="tag">{{ item.format_edition || item.format_hint }}</span>
          <span v-if="item.edition_issues_count > 1" class="tag tag--hot">Tienes {{ item.owned_count }} de {{ item.edition_issues_count }} · {{ pct }}%</span>
          <span v-for="t in item.tags" :key="t" class="tag">#{{ t }}</span>
        </p>
        <div v-if="item.authors.length > 0" class="sfx" role="group" aria-label="Autores">
          <button v-for="a in item.authors" :key="a" data-nav class="sfx__btn" @click="go.push({ screen: 'shelf', title: a, query: queryFor.author(a) })">{{ a }}</button>
        </div>
        <Bubble v-if="item.synopsis"><p>{{ item.synopsis }}</p></Bubble>
        <Bubble v-if="item.notes" tail="right" class="bubble--note"><p><strong>Mis notas:</strong> {{ item.notes }}</p></Bubble>
        <div class="actions">
          <button data-nav class="btn" @click="similar">Más como este</button>
          <a v-if="item.url" data-nav class="btn btn--ghost" :href="item.url" target="_blank" rel="noopener noreferrer">Whakoom <Icon name="external" :size="16" /></a>
        </div>
        <template v-if="issues.length > 0">
          <h3 class="detail__h">Números que tienes <b>{{ issues.length }}</b></h3>
          <div class="strip">
            <button v-for="(ic, n) in issues" :key="ic.comic_id || n" data-nav class="strip__item" :aria-label="issueLabel(ic, n)" @click="lightbox = n">
              <SecureImg :src="ic.local_path || ic.cover_url" alt="" /><span>{{ ic.issue_number }}</span>
            </button>
          </div>
        </template>
      </div>
    </div>
    <HintBar />
    <Lightbox v-if="lightbox !== null" :issues="issues" :start="lightbox" :title="item._title" @close="lightbox = null" />
  </section>
</template>
