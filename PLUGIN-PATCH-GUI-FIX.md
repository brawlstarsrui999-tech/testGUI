# Патч плагина: доставка ресурс-пака + диагностика

Файлы ниже — готовый набор для `DonateShop-arena-3307ecf7-donateshop`
(Paper 1.21.11, Java 21). В репозитории `testGUI` лежит только исходный ZIP,
поэтому правки собраны здесь готовыми файлами.

## 1. Новый файл

`src/main/java/com/twixrpg/donateshop/resourcepack/ResourcePackService.java`
(см. `patches/ResourcePackService.java`)

Что делает:

* `packZip()` — берёт `plugins/DonateShop/<file>` (если задан
  `resource-pack.file`) либо собирает ZIP из `resourcepack/` внутри JAR
  (в `pom.xml` этот каталог уже копируется без фильтрации — путь
  `assets/donateshop/textures/gui/*.png` в архиве сохраняется);
* `hash()` — SHA-1 считается на лету, вручную ничего не считать не нужно;
* `self-host` — поднимает свой HTTP-сервер (порт из конфига) и отдаёт ZIP,
  т.к. у большинства серверов нет публичного HTTPS, а с 1.21.9 не-HTTPS ссылки
  клиенты часто режут;
* `onJoin` — отправляет пак через тик после входа;
* `onStatus` — если клиент ответил `DECLINED` / `FAILED_DOWNLOAD` / `INVALID_URL`,
  повторяет отправку позже и пишет причину в лог (раньше ошибка была не видна);
* `send()` — `player.setResourcePack(url, sha1, prompt, force)`.

## 2. `config.yml` (добавить в конец)

```yaml
# ------------------------------------------------------------
#  Ресурс-пак Dark Fantasy GUI.
#  Оформление заголовков работает ТОЛЬКО если у клиента включён наш пак.
#  self-host: true  — плагин сам раздаёт ZIP по http://<public-host>:<port>/
#  url: "https://..." — своя ссылка (тогда self-host: false)
# ------------------------------------------------------------
resource-pack:
  enabled: true
  self-host: true
  public-host: "play.myserver.ru"   # ОБЯЗАТЕЛЬНО: IP или домен сервера
  port: 8765
  path: "/donateshop.zip"
  url: ""                          # внешняя HTTPS-ссылка, приоритетнее self-host
  file: ""                         # свой ZIP в plugins/DonateShop/, иначе — из JAR
  force: false                     # true — кик при отказе от пака (не советуем)
  resend-delay-ticks: 100
  prompt: "<gradient:#e9d5ff:#7c3aed><bold>DonateShop</bold></gradient> <#c4b5fd>Установите пак оформления магазина</#c4b5fd>"
```

Порт 8765 должен быть открыт наружу (или проксируйте его через свой веб-сервер).

## 3. `DonateShopPlugin.java`

```java
import com.twixrpg.donateshop.resourcepack.ResourcePackService;

// поле
private ResourcePackService resourcePack;

// в onEnable(), после config.load(getConfig());
resourcePack = new ResourcePackService(this);
resourcePack.start();

// в onDisable()
if (resourcePack != null) resourcePack.stop();

public ResourcePackService resourcePack() {
    return resourcePack;
}
```

В `reloadShop()` после `config.load(getConfig());` — `start()` уже сам вызывает
`stop()`, так что достаточно одной строки:

```java
if (resourcePack != null) resourcePack.start();
```

## 4. `DonshopCommand.java` — подкоманда `/donshop pack`

```java
case "pack" -> {
    if (!sender.hasPermission("donateshop.admin")) {
        sender.sendMessage(Text.mm(plugin.config().msg("no-permission")));
        return true;
    }
    ResourcePackService rp = plugin.resourcePack();
    if (rp == null || !rp.isEnabled()) {
        sender.sendMessage(Text.mm("<#f87171>Доставка ресурс-пака выключена "
                + "(config.yml → resource-pack.enabled).</#f87171>"));
        return true;
    }
    String hash = java.util.HexFormat.of().formatHex(rp.hash());
    sender.sendMessage(Text.mm("<#a7f3d0>Пак: <#f0abfc>" + rp.packZip().length
            + " байт</#f0abfc>, SHA-1: <gray>" + hash + "</gray></#a7f3d0>"));
    if (sender instanceof Player player) {
        rp.send(player);
        sender.sendMessage(Text.mm("<#c4b5fd>Пак отправлен заново — проверьте экран "
                + "подтверждения.</#c4b5fd>"));
    }
}
```

и в `onTabComplete` добавьте `"pack"` в список админских подкоманд.

## 5. `MenuManager.java`

1. Удалите мёртвые `TITLE_MAIN`, `TITLE_RANKS`, `TITLE_ITEMS`, `TITLE_CONFIRM`
   и `stripTags()` — они нигде не используются и путают.
2. **Обязательно оставьте `Component.text(glyph).font(Key.key("donateshop:gui"))`**:
   если перевести заголовок в MiniMessage (`Text.mm(...)`), тег `<font:...>`
   может не дойти до клиента, и вместо иконки будет пустой квадрат.
   Дополнительно можно собрать так:

```java
private static Component guiTitle(String glyph) {
    return Component.text()
            .append(Component.text("\uE010").font(Key.key("donateshop:gui"))) // -8px
            .append(Component.text(glyph).font(Key.key("donateshop:gui")))
            .build();
}
```

## 6. `README.md` плагина (заменить абзац про ручную установку)

> Пак доставляется автоматически: при входе клиенту приходит запрос на
> `http://<public-host>:8765/donateshop.zip` (SHA-1 считается плагином).
> Если сервер отдаёт HTTPS, укажите `resource-pack.url` и `self-host: false`.
> Проверка: `/donshop pack` — размер, SHA-1 и повторная отправка.

## 7. Если не хочется HTTP вообще

`resource-pack.url: "https://cdn.example/pack.zip"`, `self-host: false`.
SHA-1 считается автоматически из файла (`file:`), поэтому хеш в конфиге
держать не нужно — он не «протухнет» при обновлении пака.
