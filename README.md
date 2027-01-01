# Web chat for Noctalia

Ask a question from the Noctalia launcher and read streaming replies in a floating panel. Type `/gpt` for ChatGPT, `/gemini` for Google Gemini or `/deepseek` for DeepSeek. Each provider uses its own website session. No API keys are required.

## Install

Designed for Noctalia 5.8 (plugin API 26) on Hyprland with the Full launcher, bottom search and English website controls.

This is an independent plugin source. Noctalia plugins run with your user permissions. Review the [plugin and privacy details](chatgpt/README.md) before installing.

### 1. Install dependencies on Arch Linux

```sh
sudo pacman -S --needed python python-gobject gtk3 webkit2gtk-4.1 gtk-layer-shell
```

### 2. Add the plugin source

```sh
noctalia msg plugins source add mrcool git https://github.com/MrCool-888/noctalia-plugins
noctalia msg plugins update mrcool
```

### 3. Enable ChatGPT

Open the Noctalia plugin store, search for **ChatGPT** and enable it. Open the launcher, type `/gpt`, `/gemini` or `/deepseek` followed by a question and press Enter. Use **Sign in or change model** to set up the selected website. DeepSeek requires sign-in.

## Update or remove

Run `noctalia msg plugins update mrcool` to refresh this source. To remove it, disable **ChatGPT** in the plugin store and run `noctalia msg plugins source remove mrcool`.

These unofficial integrations depend on the websites’ editors and reply layouts. Website changes can affect sending and displaying replies.
