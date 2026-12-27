# 参考成品 · 便携保温杯展示台

零构建的 three.js 页面：没有打包步骤，没有外部依赖，双击 `index.html` 就能看。

## 启动

- 双击 `index.html`（`file://` 方式）。
- 或者在 `task/` 目录下运行 `python -m http.server 4173 --directory 03-reference`，再打开 `http://127.0.0.1:4173/`。

两种方式都不需要联网，也不需要安装任何依赖。页面用经典 `<script>` 标签加载三份脚本：`vendor/three.min.js`（three.js 0.149.0 的 UMD 构建，全局 `THREE`）、`src/scene-data.js`（配色数据）、`src/scene.js`（场景与交互）。没有用 ES module，所以 `file://` 下也能打开。

操作：在画布上按住左键拖拽旋转，滚轮缩放；右侧面板的三个按钮切换配色。

## 构建说明

没有构建步骤，仓库里的文件就是运行的文件。要改东西，按下面三类分别下手。

### 文件

| 文件 | 作用 |
|---|---|
| `index.html` | 页面骨架与样式：左边画布，右边 320 px 宽的参数面板。 |
| `src/scene-data.js` | 配色数据（`window.SHOWCASE_DATA`），由 `tools/gen_data.py` 生成，不要手改。 |
| `src/scene.js` | 场景：六个部件、材质、三盏灯、自写轨道相机、配色切换、状态出口。 |
| `vendor/three.min.js` | 第三方库 three.js 0.149.0（r149）的 UMD 构建，一个字节都没改。 |
| `vendor/THREE-LICENSE.txt` | three.js 的 MIT 许可证全文。 |

### 改数据

配色名称、颜色和尺寸都由 `../tools/gen_data.py` 用固定种子生成。改种子或脚本里的取值范围后重新运行：

```
python tools/gen_data.py
```

脚本会同时重写 `02-inputs/colorways.csv` 和 `03-reference/src/scene-data.js`，两份文件保持一致。页面只读 `scene-data.js`（`file://` 下浏览器不能读本地 CSV），所以改完数据要刷新页面才看得到。

### 改模型与交互

模型尺寸在 `src/scene.js` 顶部的 `MODEL`（毫米），相机初值、限位和灵敏度在 `CONFIG`，都是需求原文写死的数值。改完同样不需要构建，刷新即可。

### three.js 版本

固定在 0.149.0。r150 起 three.js 弃用 UMD 构建，r160 把它移除了；这一版不用 ES module，`file://` 下能直接打开，也不需要 import map。

## 状态出口 window.__SHOWCASE__

这是需求 R3 的一部分：页面启动后挂出一个只读对象，验收脚本 `04-rubric/check.py` 只读它来断言。取值都从场景、材质和页面元素上现读，不是写死的副本。

| 字段 | 内容 |
|---|---|
| `camera` | `azimuthDeg`（方位角）、`pitchDeg`（俯仰角）、`distance`（距离）、`position`（真实相机对象的位置）、`target`（目标点） |
| `cameraObject` | 真实的 THREE.PerspectiveCamera 对象（只读引用） |
| `targetObject` | 相机看向的目标点 THREE.Vector3（只读引用） |
| `sceneObject` | 真实的 THREE.Scene 对象（只读引用） |
| `limits` | 俯仰角与距离的限位 |
| `colorwayId` | 当前配色的 `colorway_id` |
| `meshCount` | 场景里的 Mesh 数量 |
| `parts` | 六个部件的 id、几何体类型、材质类型、当前颜色、屏幕投影包围盒、取样点 |
| `lights` | 场景里的灯（类型与强度） |
| `materials` | 杯身、杯盖、密封圈三处材质当前的颜色 |
| `readouts` | 面板上显示的名称与三个尺寸文本 |
| `canvas` | 画布的 CSS 尺寸与像素比 |
| `renderer` | WebGL 版本、上下文是否丢失、上下文丢失次数、已渲染帧数、three.js 版本 |

对象是冻结的，属性只有 getter，赋值改不动；`window.__SHOWCASE__` 本身用 `Object.defineProperty` 定义成不可写、不可配置，整体替换不了。

## 已知限制

- 只面向桌面浏览器，没有做移动端适配。
- 面板内容高约 753 px：窗口高度低于约 785 px 时要在面板内滚动；1440×420 时第三个配色按钮在视口外，要先滚面板才能点到。合同只要求 1440×900。
- 没有环境贴图，金属度只调在 0.3 以内。
- 阴影只来自主光，展台和杯盖接收阴影；阴影贴图是 2048×2048。
- 页面按需渲染，只有相机、配色或窗口尺寸变化时才画一帧，没有自动旋转。
- WebGL 上下文丢失后恢复时，页面会自己重画一帧。
