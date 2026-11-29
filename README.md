# Limelight Multi-Ball Tracker & Route Planner

A Python-based FTC robotics testing tool that uses a Limelight camera to detect multiple balls, calculate their positions relative to the robot, and generate optimized collection routes based on the robot's intake geometry.

The application runs a local web dashboard, allowing real-time visualization, configuration, testing, and data collection without requiring a robot connection.

## Features

### Ball Detection & Tracking
- Supports Limelight Retro and Neural Detector pipelines.
- Detects and tracks multiple balls simultaneously.
- Estimates ball distance and position using camera geometry.
- Supports custom detector class filtering.
- Stable ball IDs using angle and area-based matching.
- Position smoothing and duplicate detection filtering.
- Live detection polling and frozen detection snapshots.

### Distance & Position Calculation
- Calculates forward and lateral distance from the robot.
- Accounts for camera mounting height, downward tilt, and ball radius.
- Supports camera forward/right offsets and yaw rotation.
- Supports standard (`tx`, `ty`) and optical (`txnc`, `tync`) angles.
- Converts camera-relative coordinates into robot-relative coordinates.

### Intake-Aware Route Planning
- Generates collection routes for up to four selected balls.
- Takes intake width and front offset into account.
- Accounts for ball radius, edge clearance, and extra drive-through distance.
- Supports returning to the starting position.
- Estimates collection time based on robot speed and pickup delay.
- Visualizes collection paths, repositioning movements, and intake coverage.

### Visualization & Dashboard
- Local browser-based dashboard.
- Live Limelight camera preview.
- Robot-centric top-down ball and route visualization.
- FTC field visualization using 144 × 144 inch field coordinates.
- Configurable robot field position and heading.
- Real-time ball detection table.
- Demo mode with four simulated balls.

### Data Export
- Export detection data to CSV.
- Save ball positions, camera settings, and robot configuration.
- Export route information and estimated travel time.
- Compare calculated camera distance against manually measured distances.

## Requirements

- Python 3.8 or newer.
- Limelight camera (tested with Limelight 3A).
- PC connected to the same network as the Limelight.
- Modern web browser.

**No additional Python packages are required.** The application uses Python's standard library.

## Getting Started

1. Download or clone this repository.
2. Run the Python script:

   ```bash
   python limelight_tracker.py
   ```

3. The application automatically opens the dashboard in your default browser.
4. Connect your PC to the Limelight network.
5. Enter the camera IP address (default: `172.28.0.1`).
6. Configure the camera geometry and expected pipeline.
7. Click **Connect / Apply Setup**.
8. Start the camera preview and begin tracking balls.

Keep the terminal open while using the application. Press `Ctrl+C` to stop the server.

## Camera Configuration

The application retrieves detection results from the Limelight REST API:

```text
http://<LIMELIGHT_IP>:5807/results
```

The camera preview uses:

```text
http://<LIMELIGHT_IP>:5800
```

Camera settings are accessible through:

```text
http://<LIMELIGHT_IP>:5801
```

The selected pipeline ID must match the expected pipeline configured in the dashboard.

For multi-ball tracking, configure the pipeline to output individual targets.

## Calibration

Accurate distance measurements depend on correct camera geometry.

The following parameters can be configured:

| Parameter | Description |
|---|---|
| Lens Height | Camera lens height above the floor |
| Ball Radius | Radius of the tracked ball |
| Downward Tilt | Camera angle relative to the horizontal |
| Forward Offset | Camera position relative to robot center |
| Right Offset | Lateral camera offset |
| Camera Yaw | Camera rotation relative to robot forward |
| Pipeline ID | Expected Limelight pipeline |

All geometry measurements are entered in centimeters, while angular measurements use degrees.

The calculations assume a level floor, a stationary camera, and that the detected target point corresponds to the ball center.

## Route Planning Configuration

The route planner supports configurable robot and intake dimensions:

- Intake opening width.
- Robot center to intake front distance.
- Ball edge clearance.
- Additional drive-through distance.
- Robot speed.
- Pickup delay.
- Optional return to starting position.

The planner uses a bounded candidate search to find short collection routes. It is an experimental route planner, not a guaranteed globally optimal pathfinding algorithm.

## Demo Mode

You can enable Demo Mode to test the dashboard without connecting a Limelight.

It generates four simulated ball detections, allowing you to experiment with:
- Ball tracking.
- Distance calculations.
- Route generation.
- Intake geometry.
- Field visualization.

## Limitations

- Distance accuracy depends on camera calibration and detection quality.
- Ball tracking uses angle and area matching rather than odometry.
- The route planner supports a maximum of four selected balls.
- Route planning does not account for obstacles, robot body collisions, acceleration, or turning time.
- Camera preview and detection data are not frame-synchronized.
- No robot driving commands are sent; this is a PC-side testing and visualization tool.

## Project Status

**Version 1.0 – Initial Release**

Developed as a personal FTC robotics project for testing Limelight-based multi-ball detection, distance estimation, and intake-aware route planning.

