# ChatGPT for Noctalia

Ask ChatGPT from the Noctalia launcher with `/gpt` and scroll through the whole conversation, send follow-ups, and open links in your default browser. Use a guest session or sign in through the provider. No API key is required.

## Install

Designed for Noctalia 5.8 (plugin API 26) on Hyprland with the Full launcher, bottom search and English ChatGPT controls.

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

Open the Noctalia plugin store, search for **ChatGPT** and enable it. Open the launcher, type `/gpt` followed by a question and press Enter.

## Update or remove

Run `noctalia msg plugins update mrcool` to refresh this source. To remove it, disable **ChatGPT** in the plugin store and run `noctalia msg plugins source remove mrcool`.

This unofficial integration uses the ChatGPT website. Website changes can affect model detection and answer rendering.
