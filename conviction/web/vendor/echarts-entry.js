import * as echarts from "echarts/core";
import { GaugeChart, TreemapChart, ScatterChart, LineChart } from "echarts/charts";
import { GridComponent, TooltipComponent, MarkLineComponent } from "echarts/components";
import { SVGRenderer } from "echarts/renderers";
echarts.use([GaugeChart, TreemapChart, ScatterChart, LineChart, GridComponent, TooltipComponent, MarkLineComponent, SVGRenderer]);
window.echarts = echarts;
