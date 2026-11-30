package com.twixrpg.donateshop.resourcepack;

import com.twixrpg.donateshop.DonateShopPlugin;
import com.twixrpg.donateshop.Text;
import net.kyori.adventure.text.Component;
import org.bukkit.configuration.ConfigurationSection;
import org.bukkit.entity.Player;
import org.bukkit.event.EventHandler;
import org.bukkit.event.Listener;
import org.bukkit.event.player.PlayerJoinEvent;
import org.bukkit.event.player.PlayerResourcePackStatusEvent;

import java.io.BufferedInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

/**
 * Доставка ресурс-пака Dark Fantasy GUI игрокам.
 *
 * Оформление GUI работает только если у клиента включён наш пак. Раньше пак
 * нужно было ставить вручную в .minecraft/resourcepacks, поэтому у большинства
 * игроков заголовки выглядели «сломанными». Здесь два способа доставки
 * (config.yml -> resource-pack):
 *   url       — прямая HTTPS-ссылка на ZIP, клиент качает сам;
 *   self-host — плагин сам отдаёт ZIP по http://host:port/path (по умолчанию).
 */
public final class ResourcePackService implements Listener {

    private static final String[] PACK_FILES = {
            "pack.mcmeta",
            "pack.png",
            "assets/donateshop/font/gui.json",
            "assets/donateshop/textures/gui/main.png",
            "assets/donateshop/textures/gui/ranks.png",
            "assets/donateshop/textures/gui/durations.png",
            "assets/donateshop/textures/gui/items.png",
            "assets/donateshop/textures/gui/confirm.png",
    };

    private final DonateShopPlugin plugin;
    private byte[] cachedZip;
    private byte[] cachedHash;
    private ServerSocket serverSocket;
    private ExecutorService httpPool;

    public ResourcePackService(DonateShopPlugin plugin) {
        this.plugin = plugin;
    }

    // ---------------------------------------------------------------- config

    private ConfigurationSection cfg() {
        return plugin.getConfig().getConfigurationSection("resource-pack");
    }

    private boolean enabled() {
        ConfigurationSection s = cfg();
        return s != null && s.getBoolean("enabled", false);
    }

    private boolean selfHost() {
        ConfigurationSection s = cfg();
        return s != null && s.getBoolean("self-host", true);
    }

    private boolean force() {
        ConfigurationSection s = cfg();
        return s != null && s.getBoolean("force", false);
    }

    private String externalUrl() {
        ConfigurationSection s = cfg();
        return s == null ? "" : s.getString("url", "");
    }

    private int port() {
        ConfigurationSection s = cfg();
        return s == null ? 8765 : s.getInt("port", 8765);
    }

    private String publicHost() {
        ConfigurationSection s = cfg();
        return s == null ? "" : s.getString("public-host", "");
    }

    private String path() {
        ConfigurationSection s = cfg();
        String p = s == null ? "/donateshop.zip" : s.getString("path", "/donateshop.zip");
        return p.startsWith("/") ? p : "/" + p;
    }

    public boolean isEnabled() {
        return enabled();
    }

    private int resendDelayTicks() {
        ConfigurationSection s = cfg();
        return s == null ? 100 : Math.max(20, s.getInt("resend-delay-ticks", 100));
    }

    // ---------------------------------------------------------------- lifecycle

    /** Можно вызывать повторно (/donshop reload): прошлый сервер закрывается. */
    public void start() {
        stop();
        cachedZip = null;
        cachedHash = null;
        if (!enabled()) {
            return;
        }
        plugin.getServer().getPluginManager().registerEvents(this, plugin);
        if (selfHost()) {
            try {
                serverSocket = new ServerSocket();
                serverSocket.setReuseAddress(true);
                serverSocket.bind(new InetSocketAddress(port()));
                httpPool = Executors.newFixedThreadPool(2);
                Thread t = new Thread(this::acceptLoop, "DonateShop-ResourcePack");
                t.setDaemon(true);
                t.start();
                plugin.getLogger().info("[DonateShop] Ресурс-пак раздаётся плагином: "
                        + url() + " (sha1 " + HexFormat.of().formatHex(hash()) + ")");
            } catch (IOException e) {
                serverSocket = null;
                plugin.getLogger().warning("[DonateShop] Не удалось открыть порт " + port()
                        + " для ресурс-пака: " + e.getMessage()
                        + ". Укажите resource-pack.url или другой port.");
            }
        } else if (!externalUrl().isBlank()) {
            plugin.getLogger().info("[DonateShop] Ресурс-пак: внешняя ссылка " + externalUrl());
        } else {
            plugin.getLogger().warning("[DonateShop] resource-pack.enabled: true, но не задан "
                    + "ни url, ни self-host — игрокам пак не отправляется.");
        }
    }

    public void stop() {
        org.bukkit.event.HandlerList.unregisterAll(this);
        if (serverSocket != null) {
            try {
                serverSocket.close();
            } catch (IOException ignored) {
                // закрываемся молча
            }
            serverSocket = null;
        }
        if (httpPool != null) {
            httpPool.shutdownNow();
            httpPool = null;
        }
    }

    // ---------------------------------------------------------------- http

    private void acceptLoop() {
        while (serverSocket != null && !serverSocket.isClosed()) {
            try {
                Socket socket = serverSocket.accept();
                if (httpPool != null) {
                    httpPool.submit(() -> serve(socket));
                } else {
                    socket.close();
                }
            } catch (IOException e) {
                if (serverSocket == null || serverSocket.isClosed()) return;
                plugin.getLogger().warning("[DonateShop] Ошибка HTTP ресурс-пака: " + e.getMessage());
            }
        }
    }

    /** Минимальный HTTP/1.1: отдаём ZIP на GET/HEAD, остальное — 404. */
    private void serve(Socket socket) {
        try (Socket s = socket) {
            s.setSoTimeout(10_000);
            InputStream in = new BufferedInputStream(s.getInputStream());
            StringBuilder head = new StringBuilder();
            int prev = 0;
            int b;
            while ((b = in.read()) != -1) {
                head.append((char) b);
                if (head.length() > 8192) break;
                if (b == '\n' && (prev == '\n' || head.toString().endsWith("\r\n\r\n"))) break;
                prev = b;
            }
            String requestLine = head.toString().split("\r?\n", 2)[0];
            String method = requestLine.split(" ")[0].toUpperCase(Locale.ROOT);
            String target = requestLine.split(" ").length > 1 ? requestLine.split(" ")[1] : "/";
            String pathOnly = target.split("\\?", 2)[0];
            byte[] zip = packZip();
            OutputStream out = s.getOutputStream();
            if (!"GET".equals(method) && !"HEAD".equals(method)) {
                out.write("HTTP/1.1 405 Method Not Allowed\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"
                        .getBytes(StandardCharsets.US_ASCII));
            } else if (!pathOnly.equals(path()) && !"/".equals(pathOnly)) {
                byte[] body = "Not found".getBytes(StandardCharsets.UTF_8);
                out.write(("HTTP/1.1 404 Not Found\r\nContent-Type: text/plain\r\nContent-Length: "
                        + body.length + "\r\nConnection: close\r\n\r\n").getBytes(StandardCharsets.US_ASCII));
                out.write(body);
            } else {
                out.write(("HTTP/1.1 200 OK\r\nContent-Type: application/zip\r\nContent-Length: "
                        + zip.length + "\r\nAccept-Ranges: none\r\nConnection: close\r\n\r\n")
                        .getBytes(StandardCharsets.US_ASCII));
                if (!"HEAD".equals(method)) {
                    out.write(zip);
                }
            }
            out.flush();
        } catch (IOException e) {
            plugin.getLogger().fine("[DonateShop] HTTP ресурс-пака: " + e.getMessage());
        }
    }

    // ---------------------------------------------------------------- sending

    /** Отправить пак игроку, если доставка включена. */
    public void send(Player player) {
        if (!enabled()) return;
        String url = url();
        if (url == null) {
            return;
        }
        try {
            player.setResourcePack(url, hash(), prompt(), force());
        } catch (RuntimeException e) {
            plugin.getLogger().warning("[DonateShop] Не удалось отправить ресурс-пак "
                    + player.getName() + ": " + e.getMessage());
        }
    }

    private Component prompt() {
        ConfigurationSection s = cfg();
        String raw = s == null ? "" : s.getString("prompt", "");
        return raw.isBlank() ? null : Text.mm(raw);
    }

    @EventHandler
    public void onJoin(PlayerJoinEvent event) {
        Player player = event.getPlayer();
        // отправка в следующем тике: на входе клиент ещё не готов принять пакет
        plugin.getServer().getScheduler().runTaskLater(plugin, () -> {
            if (player.isOnline()) send(player);
        }, 20L);
    }

    /** Клиент не загрузил пак (DECLINED/FAILED_DOWNLOAD/...) — повторим позже. */
    @EventHandler
    public void onStatus(PlayerResourcePackStatusEvent event) {
        if (event.getStatus() == PlayerResourcePackStatusEvent.Status.SUCCESSFULLY_LOADED) {
            return;
        }
        Player player = event.getPlayer();
        plugin.getServer().getScheduler().runTaskLater(plugin, () -> {
            if (player.isOnline()) send(player);
        }, resendDelayTicks());
        plugin.getLogger().info("[DonateShop] Ресурс-пак для " + player.getName() + ": "
                + event.getStatus() + " — повторная отправка через " + resendDelayTicks() + " тиков.");
    }

    // ---------------------------------------------------------------- pack bytes

    /**
     * ZIP ресурс-пака: отдельный файл из папки плагина (resource-pack.file),
     * иначе — собранный из resourcepack/ внутри JAR.
     */
    public synchronized byte[] packZip() {
        if (cachedZip != null) return cachedZip;

        ConfigurationSection s = cfg();
        String file = s == null ? "" : s.getString("file", "");
        if (!file.isBlank()) {
            try {
                cachedZip = Files.readAllBytes(plugin.getDataFolder().toPath().resolve(file));
                plugin.getLogger().info("[DonateShop] Ресурс-пак прочитан из файла: " + file
                        + " (" + cachedZip.length + " байт)");
                return cachedZip;
            } catch (IOException e) {
                plugin.getLogger().warning("[DonateShop] Файл ресурс-пака " + file
                        + " не найден — собираю пак из JAR.");
            }
        }
        cachedZip = buildZipFromJar();
        return cachedZip;
    }

    public byte[] hash() {
        if (cachedHash == null) cachedHash = sha1(packZip());
        return cachedHash;
    }

    private byte[] buildZipFromJar() {
        ByteArrayOutputStream out = new ByteArrayOutputStream(64 * 1024);
        int added = 0;
        try (ZipOutputStream zos = new ZipOutputStream(out, StandardCharsets.UTF_8)) {
            for (String name : PACK_FILES) {
                try (InputStream in = plugin.getResource("resourcepack/" + name)) {
                    if (in == null) continue;
                    zos.putNextEntry(new ZipEntry(name));
                    in.transferTo(zos);
                    zos.closeEntry();
                    added++;
                }
            }
        } catch (IOException e) {
            plugin.getLogger().severe("[DonateShop] Ошибка сборки ресурс-пака: " + e.getMessage());
        }
        if (added == 0) {
            plugin.getLogger().severe("[DonateShop] В JAR нет resourcepack/ — пак пустой!");
        }
        return out.toByteArray();
    }

    private String url() {
        String external = externalUrl();
        if (!external.isBlank()) return external;
        if (!selfHost() || serverSocket == null) return null;
        String host = publicHost().isBlank()
                ? plugin.getServer().getIp()
                : publicHost();
        if (host == null || host.isBlank() || "0.0.0.0".equals(host) || "*".equals(host)) {
            plugin.getLogger().warning("[DonateShop] Укажите resource-pack.public-host "
                    + "(IP или домен сервера) — иначе ссылка на пак не собирается.");
            return null;
        }
        return "http://" + host + ":" + port() + path();
    }

    static byte[] sha1(byte[] data) {
        try {
            return MessageDigest.getInstance("SHA-1").digest(data);
        } catch (NoSuchAlgorithmException e) {
            return new byte[20];
        }
    }
}
