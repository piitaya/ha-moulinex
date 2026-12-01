# Moulinex for Home Assistant

This integration lets you follow your connected [Moulinex](https://www.moulinex.com) Cookeo multicooker from Home Assistant. You can see what the appliance is doing, which program is running, and how far the preheating or the pressure release has progressed.

It connects to the cloud service of the appliance's mobile app with your account, and the appliance pushes its state as it changes. The same appliances are sold under the Tefal and Krups brands in some countries, and those accounts work too.

With your Cookeo in Home Assistant, you can get a notification when your meal has been kept warm for a while, turn on the range hood while the appliance releases its pressure, or show the cooking state on a kitchen dashboard.

This is a community integration. It is not affiliated with Moulinex or Groupe SEB.

## Supported devices

The following devices are known to be supported:

- Cookeo Touch WiFi
- Cookeo Touch Pro WiFi
- Cookeo Touch Mini WiFi
- Cookeo Infinity

The other Cookeo models that connect to Wi-Fi, the Cookeo 9-in-1, 10-in-1, and Infinity Autostir, are expected to work but have not been tested. The same appliances are sold as Cook4me by Tefal and Krups.

Cookeo models that only connect to the app over Bluetooth, such as the Cookeo Connect, are not supported.

## Installation

You need Home Assistant 2026.11 or newer.

[![Open the repository in the Home Assistant Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=piitaya&repository=ha-moulinex&category=integration)

1. Open the link above on a device that can reach your Home Assistant instance, and install **Moulinex** from the Marketplace.
2. Restart Home Assistant if it asks for it.

## Configuration

Your appliance must be connected to Wi-Fi and added to your account in the mobile app of its brand. You need the email address and the password of that account.

1. Go to **Settings** > **Devices & services**.
2. Select **Add integration** and search for **Moulinex**.
3. Follow the instructions on screen.

Home Assistant can also discover the appliance on your network and suggest the integration. You still log in with your account to finish the setup.

| Field | Description |
| --- | --- |
| Country | The country you selected when you created the account. The country of your Home Assistant instance is selected by default. An account only works with its own country. |
| Email | The email address of the account you use in the app of your appliance. |
| Password | The password of that account. Home Assistant only uses it to log in and does not store it. |
| Language | Only asked for Switzerland, where accounts depend on the language of the app: German (Moulinex), French, Italian, or German (Krups). |

After setup, Home Assistant creates one device for each compatible appliance of your account. Appliances you add to the account later show up on their own.

## Supported functionality

### Sensors

Each appliance provides the following sensors:

- **State**: What the appliance is doing, such as preheating, cooking, releasing the pressure, or keeping the food warm. It is idle when the appliance is on and nothing is running. This is the main sensor of the device, so it carries the name of the appliance.
- **Program**: The program that is selected or running, such as **High pressure** or **Browning**. It is unknown when no program is selected.
- **Progress**: The progress of the preheating and of the pressure release, as a percentage. It is unknown during the rest of the program.
- **Mode**: How the cooking was started: by hand, from a program, from a recipe, or from an ingredient.
- **Cooking started**: When the current phase started, such as the preheating or the cooking itself.
- **Estimated end**: When the countdown of the program ends. It is unknown for programs without a duration.
- **Target temperature**: The temperature set for the program, when it has one.
- **Recipe**: The title of the recipe or of the ingredient being cooked.
- **Recipe step**: The number of the current step of the recipe.

### Binary sensors

- **Connectivity**: Whether the appliance is turned on and connected to Wi-Fi. This sensor stays available while the appliance is off.

## Automation examples

### Notify when the meal has been kept warm for a while

When the cooking is finished, the Cookeo keeps the food warm. Get a notification on your phone when that has lasted 30 minutes, so the meal is not forgotten.

```yaml
alias: "Notify when the Cookeo has kept the meal warm for 30 minutes"
triggers:
  - trigger: state
    entity_id: sensor.cookeo
    to: "keep_warm"
    for:
      minutes: 30
actions:
  - action: notify.send_message
    target:
      entity_id: notify.my_phone
    data:
      message: "The Cookeo has been keeping your meal warm for 30 minutes."
```

### Turn on the range hood during the pressure release

At the end of a pressure-cooking program, the Cookeo releases a lot of steam. Turn on the range hood when the pressure release starts, and turn it off again when it is over.

```yaml
alias: "Run the range hood while the Cookeo releases its pressure"
triggers:
  - trigger: state
    entity_id: sensor.cookeo
    to: "depressurization"
actions:
  - action: fan.turn_on
    target:
      entity_id: fan.range_hood
  - wait_for_trigger:
      - trigger: state
        entity_id: sensor.cookeo
        from: "depressurization"
  - action: fan.turn_off
    target:
      entity_id: fan.range_hood
```

## Data updates

The appliance pushes its state to Home Assistant as soon as it changes, so nothing is fetched on a schedule. When Home Assistant starts, or when the appliance comes back online, the integration asks the appliance for its current state.

## Known limitations

- The integration only reports what the appliance is doing. You cannot start, stop, or configure a program from Home Assistant.
- The sensors are unavailable while the appliance is turned off or not connected to Wi-Fi. Only the **Connectivity** sensor keeps reporting.
- The appliance reports its progress in steps of about 5%, so the **Progress** sensor can stay on the same value for a few minutes at the beginning of the preheating.

## Troubleshooting

### The sensors show as unavailable

The appliance is turned off, unplugged, or out of reach of your Wi-Fi. The sensors come back a few seconds after the appliance is back online. It can take up to 30 seconds for Home Assistant to notice that an appliance was unplugged.

### The email or password is refused

Check that you selected the country of your account. An account created in one country is not known in another one, even when the email and the password are correct. After several refused attempts, the account is locked for 15 minutes.

### No appliance is found on the account

In Switzerland, check that you selected the language you use in the app. An account only shows its appliances in its own language.

### Home Assistant asks you to log in again

The app's cloud service stopped accepting the saved login. Open the repair shown in **Settings** and log in again with the same account.

## Removing the integration

1. Go to **Settings** > **Devices & services** and select **Moulinex**.
2. Open the menu of the account and select **Delete**.

<!-- ha-marketplace:exclude-start -->

## Development

The integration uses the [aiomoulinex](https://github.com/piitaya/python-moulinex) library to talk to the cloud service.

```shell
uv venv --python 3.14
uv pip install -r requirements_test.txt
.venv/bin/mypy
.venv/bin/pytest
```

<!-- ha-marketplace:exclude-end -->
