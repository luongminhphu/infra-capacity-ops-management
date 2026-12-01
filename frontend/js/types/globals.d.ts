// Globals of the no-build frontend (vendor scripts + cross-file functions). Declared only as far as @ts-check files need.
declare const Chart: any;
declare const cytoscape: any;
declare const echarts: any;
declare const lucide: any;
interface Window { onApiUnauthorized?: () => void; Chart?: unknown }
