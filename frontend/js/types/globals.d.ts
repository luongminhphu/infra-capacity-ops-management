// Globals of the no-build frontend (vendor scripts + cross-file functions). Declared only as far as @ts-check files need.
declare const Chart: any;
declare const cytoscape: any;
declare const echarts: any;
declare const lucide: any;
declare const icoTheme: { choice(): 'system' | 'light' | 'dark'; next(): 'system' | 'light' | 'dark'; set(choice: string): void };   // js/theme-init.js
interface Window { onApiUnauthorized?: () => void; Chart?: unknown }
