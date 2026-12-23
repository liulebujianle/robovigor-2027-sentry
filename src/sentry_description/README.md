# sentry_description

哨兵整车模型包（Nano-B 真机与 PC 仿真共用）。TF 树与外参见 [docs/frames_and_tf.md](../../docs/frames_and_tf.md)。

- `urdf/chassis.xacro`：四全向轮 X 型底盘，新增 `base_footprint -> base_link`。
- `urdf/gimbal.xacro`：大 Yaw（360° 连续）、小 Yaw（±45°）。
- `urdf/sensors.xacro`：Mid-360S、Odin1 Lite、自瞄相机，外参读自 `config/frames.yaml`。
- `meshes/navigation/*.dae`：总装显示网格，轮毂和滚子独立着色。
- 预览：`ros2 launch sentry_description sentry_description.launch.py rviz:=true preview_joints:=true`

## 2026-12-23 总装导出

启动仍使用 `urdf/sentry.urdf.xacro`。同目录 `sentry.urdf` 是默认参数的展开结果。修改 Xacro 或外参后，在已加载工作空间的 ROS 2 环境中重新运行
`xacro urdf/sentry.urdf.xacro > urdf/sentry.urdf`。仿真子工作空间保留自己的根坐标系及默认水平扫描设置。

- 车体来自哨兵总装.SLDASM 的显示三角面，SHA-256 为 `1603d816044d90acff0f7161d34754f31e6c60ac55f6957dcdbc276485d43f4e`。按零件减面，保留原四轮与大小 yaw 的运动关系。为便于查看传感器，省略雷达壳和 Odin 前亚克力板。零件2、零件3没有缓存面。
- [Livox Mid-360S](https://www.livoxtech.com/mid-360s/downloads) 使用 mid-360S.stp，含接头。安装底面在局部 Z = −25.9171 mm，和 CAD 支架吻合。使用水平扫描时仅在 visual 上恢复 −48°。连接器朝向按局部 −X 处理，实车请复核。
- [留形 Odin1 Lite](https://manifoldtechltd.github.io/wiki/odin_series/odin1lite/3.%20Installation%20Guide_) 使用 O1-Lite-20260506-V1.1.stp。保留原仿真扫描出口和相机近似外参。
- 旧版 smooth_navigation_visuals.py 会生成简化底盘和近似雷达外壳，运行时应另选输出目录。碰撞体、质量和惯量沿用项目估值。
