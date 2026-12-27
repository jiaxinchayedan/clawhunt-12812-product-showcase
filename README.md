# 便携保温杯展示台 · Visual Coding 3D 场景

一道自拟的 Visual Coding 3D 场景题：场景是产品展示，难度中等。题目按「原始需求、输入素材、参考成品、验收 rubric」四部分组织，全部放在 `task/` 下。

## 是什么

一只便携保温杯的网页展示台。场景里只有六个网格：杯身（LatheGeometry）、杯盖、密封圈、底座、展台（CylinderGeometry）和提环（TorusGeometry），材质是 MeshStandardMaterial，一盏 HemisphereLight 加两盏 DirectionalLight。轨道相机是自写的：拖拽旋转、滚轮缩放，带俯仰与距离限位。右侧面板有三个配色按钮，点一下换杯身、杯盖、密封圈的颜色，并显示当前配色的名称与高度、直径、容量。

配色名称、颜色和尺寸都是虚构的，不对应任何真实产品或品牌；不含真实产品照片或品牌素材。

## 怎么跑

双击 `task/03-reference/index.html`，或者在 `task/` 下运行：

```
python -m http.server 4173 --directory 03-reference
```

再打开 `http://127.0.0.1:4173/`。零构建、零外链，不需要联网。

## 怎么判

在 `task/` 下运行：

```
python 04-rubric/check.py
```

脚本用无头 Chromium（SwiftShader 软渲染）分别以 `file://` 和本地静态服务打开页面，跑 11 条判据（视觉 3 条、功能 5 条、定量 3 条），逐条打印 pass/fail 与实测值；任一条失败即非零退出。判据的判定办法与达标条件见 `task/04-rubric/rubric.md`。

依赖：Python 3 和 Playwright（`pip install playwright` 后 `playwright install chromium`）。

## 目录

```
task/
  01-brief/需求原文.md        原始需求：部件清单、配色口径、R1–R7
  02-inputs/colorways.csv     三个配色的颜色与尺寸
  02-inputs/参考图-布局.svg    1440×900 首屏布局参考图
  03-reference/               参考成品：index.html、src/、vendor/、README.md
  04-rubric/rubric.md         验收 rubric
  04-rubric/check.py          自动判定脚本
  05-licenses/来源与授权.md    素材与代码的来源与授权
  tools/gen_data.py           配色数据生成脚本（固定种子）
```

## 状态出口

页面提供只读的状态出口 `window.__SHOWCASE__`（需求 R3 的一部分），给出相机方位角、俯仰角、距离、当前配色 id、网格数等，以及真实相机、目标点与场景对象的只读引用；验收脚本只读它来断言。字段说明见 `task/03-reference/README.md`。

## 授权

第三方文件只有 `task/03-reference/vendor/` 里的 three.js 0.149.0（MIT）及其许可证全文。其余素材与代码由我方自造，逐项来源与授权口径见 `task/05-licenses/来源与授权.md`。
