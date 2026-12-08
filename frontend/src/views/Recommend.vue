<template>
  <div>
    <h2 style="color:#fff;margin:0 8px">AI Recommendation</h2>
    <p style="color:#666;margin-bottom:20px">Tell us what you're looking for, and AI will find the best products for you.</p>
    <el-input v-model="query" type="textarea" :rows="3"
              placeholder="Example: I need wireless earbuds under 500 yuan for running, good bass..."
              style="max-width:700px;margin-bottom:16px" />
    <el-row :gutter="16" style="margin-bottom:16px">
      <el-col :span="6"><el-input v-model="budget" placeholder="Budget (yuan)" clearable /></el-col>
      <el-col :span="6"><el-input v-model="category" placeholder="Category" clearable /></el-col>
      <el-col :span="6"><el-button type="primary" @click="handleRecommend" :loading="loading">Get Recommendations</el-button></el-col>
    </el-row>

    <el-card v-if="fullText" style="background:#1a1a2e;border:1px solid #2d2d44;max-width:900px">
      <h3 style="color:#fff;margin:0 0 12px">AI Response</h3>
      <div style="color:#e0e0e0;font-size:14px;line-height:1.7;white-space:pre-wrap">{{ fullText }}<span v-if="loading" style="animation:blink 1s infinite">|</span></div>
    </el-card>
    <el-empty v-else-if="!loading" description="No recommendation yet" />
  </div>
</template>

<script setup lang="ts">
import { ref } from "vue";
import { chatApi } from "@/api";

const query = ref(""); const budget = ref(""); const category = ref("");
const loading = ref(false); const fullText = ref("");

async function handleRecommend() {
  if (!query.value.trim()) return;
  loading.value = true; fullText.value = "";
  const msg = `${query.value}${budget.value ? ` Budget: ${budget.value} yuan` : ""}${category.value ? ` Category: ${category.value}` : ""}`;
  await chatApi.sendMessageStream(
    msg,
    (chunk) => (fullText.value += chunk),
    () => { loading.value = false; },
    (err) => { loading.value = false; fullText.value += `\n[Error] ${err}`; },
  );
}
</script>

<style>@keyframes blink { 0%,100%{opacity:1} 50%{opacity:0} }</style>
