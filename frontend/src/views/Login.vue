<template>
  <div style="height:100vh;display:flex;align-items:center;justify-content:center;background:#0f0f1a">
    <el-card style="width:380px;background:#1a1a2e;border:1px solid #2d2d44">
      <h2 style="color:#fff;margin:0 0 4px">🛍️ E-Shop AI</h2>
      <p style="color:#666;font-size:12px;margin-bottom:20px">Smart Shopping Assistant</p>
      <el-form label-position="top" @submit.prevent>
        <el-form-item label="Username" v-if="mode === 'register'">
          <el-input v-model="username" placeholder="at least 3 characters" />
        </el-form-item>
        <el-form-item label="Email">
          <el-input v-model="email" placeholder="you@example.com" />
        </el-form-item>
        <el-form-item label="Password">
          <el-input v-model="password" type="password" show-password @keyup.enter="submit" />
        </el-form-item>
        <el-button type="primary" style="width:100%" :loading="loading" @click="submit">
          {{ mode === "login" ? "Sign in" : "Create account" }}
        </el-button>
      </el-form>
      <div style="margin-top:14px;text-align:center;font-size:12px;color:#666">
        <span v-if="mode === 'login'">No account? <a href="#" style="color:#409eff" @click.prevent="mode = 'register'">Register</a></span>
        <span v-else>Have an account? <a href="#" style="color:#409eff" @click.prevent="mode = 'login'">Sign in</a></span>
      </div>
      <p v-if="error" style="color:#f56c6c;font-size:12px;margin-top:12px">{{ error }}</p>
    </el-card>
  </div>
</template>

<script setup lang="ts">
import { ref } from "vue";
import { useRouter } from "vue-router";
import { authApi } from "@/api";
import { useAuthStore } from "@/stores/app";

const router = useRouter();
const authStore = useAuthStore();
const mode = ref<"login" | "register">("login");
const username = ref(""); const email = ref(""); const password = ref("");
const loading = ref(false); const error = ref("");

async function submit() {
  error.value = "";
  if (!email.value || password.value.length < 6) { error.value = "Enter an email and a password of at least 6 characters."; return; }
  if (mode.value === "register" && username.value.length < 3) { error.value = "Username must be at least 3 characters."; return; }
  loading.value = true;
  try {
    const res = mode.value === "login"
      ? await authApi.login(email.value, password.value)
      : await authApi.register(username.value, email.value, password.value);
    const d = res.data;
    authStore.login({ id: d.user_id, username: d.username, email: email.value }, d.access_token);
    router.push("/");
  } catch (e: any) {
    error.value = e?.response?.data?.detail || e?.message || "Request failed";
  } finally { loading.value = false; }
}
</script>
