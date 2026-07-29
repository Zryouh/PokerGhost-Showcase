import { createApp } from 'vue'
import './style.css'
import App from './App.vue'
import VueApexCharts from "vue3-apexcharts"; // <--- IMPORT

const app = createApp(App);
app.use(VueApexCharts); // <--- ACTIVATION
app.mount('#app');