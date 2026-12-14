# Limelight Multi-Ball Tracker

A Python-based FTC Limelight testing tool that detects multiple balls, estimates their positions relative to the robot, and calculates collection routes using the robot's intake geometry.

The project includes a browser-based dashboard for live camera monitoring, ball tracking, route visualization, and distance accuracy testing. It can also run in Demo Mode without a physical Limelight.

## Features

### Ball Detection & Distance Estimation
- Reads detection results directly from the Limelight REST API.
- Supports both **Retro** and **Detector** target arrays.
- Calculates ball distance using camera height, ball radius, downward camera tilt, and target angles.
- Converts camera-relative coordinates into robot-relative forward/right coordinates.
- Supports camera position offsets and yaw correction.
- Supports both `tx` / `ty` and `txnc` / `tync` angle measurements.
- Optional Detector class filtering and pipeline ID verification.

### Ball Tracking & Filtering
- Assigns stable IDs to detected balls across frames.
- Matches detections using horizontal angle, vertical angle, and target area.
- Smooths position measurements to reduce jitter.
- Filters duplicate detections within the same frame.
- Temporarily preserves IDs when a ball disappears.
- Allows freezing detections and manually selecting up to four balls.

### Intake-Aware Route Planning
- Calculates collection routes using the robot's intake width and geometry.
- Accounts for ball radius, intake front offset, edge clearance, and extra drive-through distance.
- Groups multiple balls into collection passes when possible.
- Supports up to four selected balls.
- Can calculate a return route to the starting position.
- Includes a route visualization showing intake coverage and robot-centre movement.
- Provides estimated travel distance and collection time based on measured robot speed.

The route planner uses a bounded candidate search. It finds a short feasible route but does not guarantee a globally optimal solution.

### Browser Dashboard
- Live Limelight camera preview.
- Top-down ball position visualization.
- Detection table with ball IDs and coordinates.
- Adjustable camera and robot geometry.
- Configurable tracking and duplicate-filtering tolerances.
- Demo Mode with four simulated balls.
- CSV export containing detection, route, geometry, and optional accuracy data.

## Requirements

- Python 3.8 or newer.
- A Limelight camera connected to the same network as the computer running the application.
- A modern web browser.

**No external Python packages are required.** The application uses Python's standard library.

## Installation & Usage

1. Clone or download this repository:

   ```bash
   git clone https://github.com/BigMathew/Limelight-MultiBall-Tracker.git
   ```

2. Open the project directory:

   ```bash
   cd Limelight-MultiBall-Tracker
   ```

3. Run the Python application:

   ```bash
   python limelight_tracker.py
   ```

   Keep the `web/` directory next to `limelight_tracker.py`. It contains the dashboard HTML, styles, tracking algorithms, map renderer, and browser controls.

4. The dashboard opens in **Demo** with four simulated balls. Select **Live** to use the default camera address, or enter another address and click **Connect**.

5. Keep the terminal open while using the application. Press `Ctrl + C` to stop the server.

## Dashboard controls

- **Settings** opens camera geometry and ball matching. Select **Apply camera settings** after calibration.
- **Camera preview** in Live mode shows the stream alongside the map. Closing the preview stops the stream.
- **Edit** beside Collection route changes intake dimensions and robot speed.
- **Freeze** holds the detections so you can select up to four balls in the table. **Resume** restores automatic selection.
- **Check accuracy** compares a measured distance to the camera estimate. **Export CSV** saves the current frame.

## BIOBUZZ field coordinates

The map uses the nominal 144 × 144 inch field in the [2026–27 FIRST arena manual](https://ftc-resources.firstinspires.org/ftc/game/manual-09), with the red alliance on the left. The central hive is shown in one fixed configuration. The field elements are visual references. The route planner does not check for collisions.

Click the field or enter the robot centre and heading in **Robot pose**. The initial pose is an example at Pedro (24, 18, 90°). Set the actual pose before interpreting live field coordinates. The camera reports robot-relative measurements and does not update the robot pose.

| Frame | Origin | Positive X | Positive Y | Heading at 0° |
| --- | --- | --- | --- | --- |
| Pedro Pathing | Bottom left | Right | Up | Right |
| FTC | Field centre | Down | Right | Down |

Both headings increase counterclockwise. The [Pedro conversion](https://pedropathing.com/docs/pathing/reference/coordinates) gives FTC X = 72 − Pedro Y, FTC Y = Pedro X − 72, and FTC heading = Pedro heading + 90° modulo 360°. See also the [FIRST field frame definition](https://ftc-docs.firstinspires.org/en/latest/game_specific_resources/field_coordinate_system/field-coordinate-system.html).

Switching frames changes axis labels, pose inputs, ball and waypoint coordinates, and CSV field columns. Robot-relative measurements stay in centimetres. Waypoints are robot-centre destinations, which can differ from ball centres when using the intake.

## Limelight Configuration

The application communicates with the Limelight through its REST API.

| Service | Port | Purpose |
|---|---:|---|
| Results API | 5807 | Detection data |
| Camera stream | 5800 | Live MJPEG preview |
| Camera settings | 5801 | Limelight configuration |

The default camera address is `172.28.0.1`.

Make sure your Limelight is configured with a suitable detection pipeline.

- **Retro pipeline:** Configure colour-based detection to produce separate target contours.
- **Detector pipeline:** Configure the neural detector and enter the exact ball class name in the dashboard if needed.

The application reads existing Limelight detections. It does not run its own object detection model.

## Camera Calibration

Accurate distance estimation requires correct camera measurements.

The dashboard provides the following parameters:

| Parameter | Description |
|---|---|
| Lens height | Height of the camera lens above the floor |
| Ball radius | Radius of the detected ball |
| Downward tilt | Camera angle relative to the horizontal plane |
| Forward offset | Camera position relative to robot centre |
| Right offset | Camera lateral position relative to robot centre |
| Camera yaw | Horizontal camera rotation relative to the robot |

The calculation assumes:
- The floor is flat and level.
- The camera has a known downward tilt.
- The detected target point corresponds to the ball-centre height.
- The camera has no roll.
- The target is below the camera's horizon.

For better results, use accurate physical measurements and compare estimated distances with measured distances.

## Route Planning Configuration

The route planner can use the following robot measurements:

- Intake opening width.
- Robot centre to intake front distance.
- Clearance at each intake edge.
- Extra drive-through distance.
- Ball radius.

Robot speed is estimated using a measured test distance and the time needed to travel it.

The estimated route time includes:
- Driving time.
- Configurable pickup delay per ball.

It does not include turning time, acceleration, obstacles, intake capacity, or robot-body collision checks.

The planner does not control the robot or send driving commands.

## CSV Export

The dashboard can export the current detection frame to CSV.

Exported data includes:
- Ball IDs and detection measurements.
- Forward and right coordinates.
- Camera and robot-relative distances.
- Selected route order and waypoints.
- Estimated route distance and time.
- Robot and camera geometry.
- Optional measured distance and absolute error.

This data can be used for calibration, testing, and comparing calculated distances against real measurements.

## Troubleshooting

**No connection to Limelight**
- Check the camera IP address.
- Make sure the computer and Limelight are connected to the same network.
- Verify that the Limelight has finished booting.

**No detected balls**
- Verify the active pipeline ID.
- Check whether the correct target source is selected.
- Make sure the pipeline produces separate target detections.
- Check the Detector class filter if using a neural detector.

**Incorrect distance measurements**
- Recheck camera height, ball radius, and downward tilt.
- Verify camera offsets and yaw.
- Check whether `ty` needs to be inverted.
- Try `txnc` / `tync` if supported by your Limelight firmware.

**Camera preview not loading**
- Retry the preview.
- Open the stream directly using port `5800`.
- Check browser local-network access permissions.

## Project Limitations

- Maximum of four balls in route planning.
- No robot odometry or field-position tracking.
- No obstacle avoidance.
- No autonomous driving or FTC robot control.
- Camera video and detection polling are not frame-synchronized.
- Ball IDs are based on detection matching, not physical object identification.
- Route optimization uses a bounded search and is not guaranteed to find the global optimum.

## Demo Mode

The dashboard starts in Demo Mode to test the dashboard and route planner without connecting a Limelight.

It generates four simulated ball detections and allows you to experiment with tracking, route planning, and visualization.

## License

Add your preferred open-source license here if you intend to distribute the project under one.