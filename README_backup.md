# 🎭 Tweenkis - Professional Blender Animation Add-on

**The Swiss Army Knife for Animators**

![Blender Version](https://img.shields.io/badge/Blender-4.0%2B%20%7C%205.0%2B-blue.svg)
![License](https://img.shields.io/badge/License-MIT-green.svg)
![Version](https://img.shields.io/badge/Version-1.4.0-brightgreen.svg)
![Status](https://img.shields.io/badge/Status-Production_Ready-brightgreen.svg)

## 🚀 Overview

Tweenkis is designed for **professional animators** migrating from Maya who need tools like "Animbot" or "TweenMachine" in Blender.

### ✨ Key Features

- **🎯 Unclamped Tweening**: Support for overshoot (>100%) and anticipation (<0%) values
- **⚡ Smart Offset**: Intelligent pose propagation with smooth falloff
- **💪 Push/Pull**: Exaggerate or flatten poses relative to surrounding keyframes
- **🎛️ Professional UI**: Clean N-Panel interface with quick preset buttons
- **🛡️ Bulletproof**: Comprehensive error handling - never crashes Blender
- **🔄 Modern**: Built for Blender 4.x+ with forward compatibility for 5.0+
- **🎨 Curve Tools**: Smooth, noise, and blend operations for fine animation control
- **👁️ Smart Trail**: Real-time motion path with spacing visualization using Geometry Nodes
- **👻 Optimized Onion Skin**: Performance-optimized ghost visualization with Bones/Mesh modes

## 📥 Installation

### Method 1: Manual Installation
1. **Download**: Clone or download this repository
2. **Copy**: Place the entire `Tweenkis` folder in your Blender add-ons directory:
   - **Windows**: `%APPDATA%\Blender Foundation\Blender\[4.x|5.x]\scripts\addons\`
   - **macOS**: `~/Library/Application Support/Blender/[4.x|5.x]/scripts/addons/`
   - **Linux**: `~/.config/blender/[4.x|5.x]/scripts/addons/`
3. **Enable**: In Blender Preferences → Add-ons, search "Tweenkis" and enable it
4. **Access**: Switch to Pose mode, open 3D Viewport sidebar (N), find "Tweenkis" tab

### Method 2: Zip Installation
1. Download as ZIP file
2. In Blender: Edit → Preferences → Add-ons → Install...
3. Select the ZIP file and install
4. Enable "Tweenkis" in the add-ons list

## 🎯 Usage Guide

### Basic Workflow

1. **Setup**: Switch to Pose mode and select bones you want to animate
2. **Position**: Ensure you're between two keyframes 
3. **Tween**: Adjust the Overshoot slider or use quick preset buttons
4. **Apply**: Click "BREAKDOWN" to create the tween

### 🎛️ UI Controls

| Control | Function | Range |
|---------|----------|-------|
| **Overshoot Slider** | Main tween factor | -50% to 150% |
| **Quick Buttons** | Instant presets | -10, 25, 50, 75, 120% |
| **BREAKDOWN** | Apply the tween | - |
| **Push/Pull** | Pose exaggeration | 0.1x to 2.0x |
| **Smart Offset** | Pose propagation mode | ±1 to 50 frames |
| **Smooth** | Average neighboring keyframes | 0.0 to 1.0 factor |
| **Noise/Wave** | Add variations to curves | 0.0 to 2.0 strength |
| **Blend Neighbor** | Blend toward adjacent poses | Left/Right direction |
| **Ease In/Out** | S-curve & C-curve transitions | 0.1 to 10.0 strength |
| **Scale Keys** | Scale relative to center/neighbors | 0.0x to 5.0x factor |
| **Time Offset** | Shift animation values in time | ±50 frames |
| **Smart Trail** | Motion path with spacing visualization | Toggle On/Off |
| **Trail Range** | Frames to sample for trail | 5 to 100 frames |
| **Trail Style** | Visualization mode | Beads/Line |
| **Create Ghosts** | Onion skin visualization | Bones/Mesh modes |
| **Ghost Steps** | Number of ghost frames | 1 to 10 steps |
| **Ghost Step Size** | Frame interval between ghosts | 1 to 10 frames |
| **Update on Release** | Performance optimization | Toggle On/Off |

### 🎨 Animation Techniques

#### Standard Tweening
- **50%**: Perfect breakdown between keyframes
- **25%**: Closer to first keyframe
- **75%**: Closer to second keyframe

#### Advanced Techniques
- **120% (Overshoot)**: Creates exaggerated motion past the target
- **-10% (Anticipation)**: Creates backing up before the motion
- **Push 1.5x**: Exaggerates the current pose
- **Pull 0.5x**: Flattens/reduces the pose intensity

#### Smart Offset Workflow
1. Enable "Smart Offset" mode
2. Click "Apply Offset" to store the original pose
3. Adjust your pose as desired
4. Click "Apply Offset" again to propagate changes to nearby frames
5. The change ripples out with smooth cosine falloff

#### Curve Tools Workflow
- **Smooth**: Select bones and click "Smooth" to average keyframe values with neighbors
- **Noise**: Add controlled randomness or wave patterns to break up mechanical motion
- **Blend Neighbor**: Gradually blend current pose toward left or right keyframes
- **Ease In/Out**: Apply S-curve (ease in-out), C-curve (ease in), or C-curve (ease out) transitions
  - Use between keyframes to create smooth acceleration/deceleration
  - Adjust strength for subtle (0.5) to extreme (10.0) curve effects
- **Scale Keys**: Scale animation values relative to different reference points
  - **Average**: Scale from rest pose (simplified center)
  - **Center**: Scale from midpoint between neighboring keyframes  
  - **Neighbors**: Scale from linear interpolation between neighbors
- **Time Offset**: Shift animation values in time without moving keyframe positions
  - Positive values: Use animation data from future frames
  - Negative values: Use animation data from past frames
  - Creates echo or lead effects in the animation
- **Fine Control**: Adjust Smooth and Noise factors in the properties panel

#### Smart Trail Workflow
- **Enable Trail**: Select a bone in Pose mode and click "Smart Trail" to show motion path
- **Automatic Following**: Trail uses Copy Transforms constraint to follow the active bone
- **Spacing Visualization**: "Beads" mode shows sphere instances revealing animation timing
- **Line Mode**: Clean curve display for simple path visualization
- **Frame Range**: Adjust "Range" to show more or fewer frames in the trail
- **Multiple Trails**: Create trails for different bones simultaneously
- **Cleanup**: Use "X" button to clear individual trails or "Clear All Trails" for scene cleanup

#### Optimized Onion Skin (Ghost) Workflow
- **Bones Mode** (Default): Fast ghost creation for armatures with automatic constraint baking
  - Duplicates armature and applies visual transforms
  - Clears IK constraints to prevent snapping
  - Color-coded: Blue for past frames, Red for future frames
- **Mesh Mode**: Full mesh ghosts with intelligent decimation for high-poly objects
  - Auto-decimates meshes >25k vertices to 10% for performance
  - Uses evaluated mesh data for accurate deformation
  - Applies transparent materials with alpha fade
- **Performance Options**:
  - **Steps**: Number of ghost frames (1-10)
  - **Step Size**: Frame interval between ghosts
  - **Update on Release**: Only refresh ghosts when scrubbing stops
- **Smart Material System**: Automatic transparency with viewport blend modes

## ⚙️ Technical Features

### Mathematical Precision
- **Custom Unclamped Slerp**: Handles rotation interpolation beyond [0,1] range
- **Shortest Path Algorithm**: Prevents 180° rotation flipping
- **Numerical Stability**: Automatic fallback to Nlerp when needed
- **Cosine Falloff**: Smooth weight distribution for offset propagation

### Professional Standards
- **Modern Blender API**: Uses latest best practices for 4.x and 5.0+ compatibility
- **Comprehensive Error Handling**: Never crashes Blender
- **Poll Methods**: Smart button enabling/disabling
- **Memory Efficient**: Minimal overhead and cleanup

### Compatibility
- **Rotation Modes**: Supports both Quaternion and Euler rotations
- **Transform Channels**: Location, Rotation, and Scale
- **Keyframe Systems**: Works with standard Blender animation
- **Bone Constraints**: Compatible with rigged characters

## 🎓 For Maya Users

Coming from Maya? Here's the translation:

| Maya Tool | Tweenkis Equivalent |
|-----------|-------------------|
| **TweenMachine** | Overshoot slider + BREAKDOWN |
| **AnimBot Tween** | Quick preset buttons |
| **Push/Pull** | Push/Pull slider |
| **Pose Offset** | Smart Offset mode |
| **Overshoot Keys** | Any value >100% |

## 🤝 Contributing

We welcome contributions! Areas of interest:
- Additional falloff curves for Smart Offset
- More quick preset buttons
- Integration with other animation tools
- Performance optimizations
- UI/UX improvements

### Development Setup
1. Clone the repository
2. Read `AI_INSTRUCTIONS.md` for coding standards
3. Check `DEV_SPECS.md` for technical requirements
4. Follow Blender add-on development best practices

## 📋 Requirements

- **Blender**: 4.0 or newer (including 5.0+)
- **Mode**: Pose mode (for bone animation)
- **Setup**: Armature with keyframes

## 🔄 Blender 5.0 Compatibility

Tweenkis is **fully compatible** with Blender 5.0! The add-on has been tested and verified to work with:

- ✅ **Blender 4.0 - 4.2**: Full compatibility
- ✅ **Blender 5.0+**: Forward compatible, tested with release version
- ✅ **API Stability**: Uses stable Blender Python APIs that remain consistent
- ✅ **Future-Proof**: Code designed to handle API evolution gracefully

### What Works in Blender 5.0:
- All core tweening functionality 
- Smart Offset with cosine falloff
- Push/Pull pose manipulation
- UI panel and controls
- Error handling and stability
- Performance optimizations

## 🐛 Troubleshooting

**Q: Buttons are grayed out?**
A: Make sure you're in Pose mode with bones selected

**Q: "Need keyframes before and after" warning?**
A: Tweening requires existing keyframes. Create keyframes on surrounding frames first

**Q: Smart Offset not working?**
A: Enable Smart Offset mode first, then apply to store original pose

**Q: Rotations flipping unexpectedly?**
A: Try switching between Quaternion and Euler rotation modes

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- Inspired by Maya's TweenMachine and AnimBot
- Built for the Blender animation community
- Special thanks to professional animators for feedback and requirements

---

**Made with ❤️ for animators, by animators**

*Tweenkis - Because animation should be powerful, not painful.*