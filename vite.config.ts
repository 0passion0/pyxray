import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwind from '@tailwindcss/vite';

export default defineConfig({
  plugins: [react(), tailwind()],
  publicDir: false,
  define: { 'process.env.NODE_ENV': JSON.stringify('production') },
  build: {
    outDir: 'pyxray/static',
    emptyOutDir: false,
    lib: {
      entry: 'src/main.tsx',
      name: 'Pyxray',
      formats: ['iife'],
      fileName: () => 'studio.js',
      cssFileName: 'studio',
    },
    cssCodeSplit: false,
    sourcemap: false,
  },
});
