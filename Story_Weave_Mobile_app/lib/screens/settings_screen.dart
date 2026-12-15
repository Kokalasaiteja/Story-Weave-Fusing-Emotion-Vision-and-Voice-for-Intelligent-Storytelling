import 'package:flutter/material.dart';
import '../config/app_version.dart';
import '../services/api_service.dart';
import '../services/storage_service.dart';
import '../theme/app_theme.dart';
import '../widgets/app_update_dialog.dart';
import '../widgets/glass_container.dart';

class SettingsScreen extends StatefulWidget {
  const SettingsScreen({super.key});

  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> {
  final TextEditingController _urlController = TextEditingController();
  final TextEditingController _apiKeyController = TextEditingController();
  bool _obscureKey = true;
  bool _isTesting = false;
  bool _isSyncing = false;
  ServerStatus? _status;

  @override
  void initState() {
    super.initState();
    _loadSettings();
  }

  Future<void> _loadSettings() async {
    final url = await StorageService.getBaseUrl();
    final key = await StorageService.getApiKey();
    if (!mounted) return;
    setState(() {
      _urlController.text = url;
      _apiKeyController.text = key ?? '';
      _status = ApiService().currentStatus;
    });
  }

  @override
  void dispose() {
    _urlController.dispose();
    _apiKeyController.dispose();
    super.dispose();
  }

  Future<void> _saveAndTest() async {
    final url = _urlController.text.trim();
    final key = _apiKeyController.text.trim();

    if (url.isNotEmpty) {
      await StorageService.setBaseUrl(url);
      ApiService().updateBaseUrl(url);
    }
    await StorageService.setApiKey(key);

    setState(() => _isTesting = true);
    final result = await ApiService().checkHealth();
    if (!mounted) return;
    setState(() {
      _status = result;
      _isTesting = false;
    });

    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(
          result == ServerStatus.online
              ? '✅ Connected to Story Weave server!'
              : '⚠️ Settings saved, but server is offline ($url).',
        ),
        backgroundColor:
            result == ServerStatus.online ? const Color(0xFF10B981) : const Color(0xFFF59E0B),
      ),
    );
  }

  Future<void> _syncNow() async {
    final url = _urlController.text.trim();
    if (url.isNotEmpty) {
      await StorageService.setBaseUrl(url);
      ApiService().updateBaseUrl(url);
    }
    setState(() => _isSyncing = true);
    final ok = await StorageService.syncWithServer();
    final stories = await StorageService.getSavedStories();
    if (!mounted) return;
    setState(() {
      _isSyncing = false;
      _status = ok ? ServerStatus.online : ServerStatus.offline;
    });

    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        content: Text(
          ok
              ? '🔄 Synced ${stories.length} stories between Mobile and Website!'
              : '⚠️ Could not reach server to sync. Check your Server URL.',
        ),
        backgroundColor: ok ? const Color(0xFF10B981) : const Color(0xFFE53935),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final primaryColor = Theme.of(context).primaryColor;
    final onPrimaryText = isDark ? Colors.black : Colors.white;

    final statusLabel = switch (_status) {
      ServerStatus.online => 'Online & Ready',
      ServerStatus.wakingUp => 'Waking Up...',
      ServerStatus.offline => 'Offline / Unreachable',
      _ => 'Not Checked',
    };
    final statusColor = switch (_status) {
      ServerStatus.online => const Color(0xFF10B981),
      ServerStatus.wakingUp => const Color(0xFFF59E0B),
      ServerStatus.offline => const Color(0xFFEF4444),
      _ => Colors.grey,
    };

    return Scaffold(
      appBar: AppBar(
        title: const Text('⚙️ Server & Sync Settings'),
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            GlassContainer(
              borderColor: isDark ? AppTheme.borderGlow : AppTheme.lightPrimary.withValues(alpha: 0.25),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      Text(
                        '🌐 Backend Server URL',
                        style: TextStyle(
                          color: isDark ? Colors.white : AppTheme.lightTextPrimary,
                          fontSize: 16,
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                        decoration: BoxDecoration(
                          color: statusColor.withValues(alpha: 0.15),
                          borderRadius: BorderRadius.circular(12),
                          border: Border.all(color: statusColor.withValues(alpha: 0.5)),
                        ),
                        child: Text(
                          statusLabel,
                          style: TextStyle(
                            color: statusColor,
                            fontSize: 11,
                            fontWeight: FontWeight.bold,
                          ),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  Text(
                    'Run "uvicorn api:app --host 0.0.0.0 --port 8000" inside Story_Weave_Web. Use 10.0.2.2 for Android Emulator, or your PC LAN IP (e.g. http://192.168.1.10:8000) on a physical phone.',
                    style: TextStyle(
                      color: isDark ? AppTheme.darkTextSecondary : AppTheme.lightTextSecondary,
                      fontSize: 12,
                      height: 1.4,
                    ),
                  ),
                  const SizedBox(height: 12),
                  TextField(
                    controller: _urlController,
                    keyboardType: TextInputType.url,
                    decoration: InputDecoration(
                      hintText: 'http://192.168.1.10:8000',
                      prefixIcon: Icon(Icons.dns_rounded, color: primaryColor),
                    ),
                  ),
                  const SizedBox(height: 10),
                  Wrap(
                    spacing: 8,
                    children: [
                      ActionChip(
                        label: const Text('Emulator (10.0.2.2)', style: TextStyle(fontSize: 12)),
                        onPressed: () => setState(() => _urlController.text = 'http://10.0.2.2:8000'),
                      ),
                      ActionChip(
                        label: const Text('Localhost (127.0.0.1)', style: TextStyle(fontSize: 12)),
                        onPressed: () => setState(() => _urlController.text = 'http://127.0.0.1:8000'),
                      ),
                    ],
                  ),
                  const SizedBox(height: 16),
                  Text(
                    '🔑 Gemini API Key (Optional)',
                    style: TextStyle(
                      color: isDark ? Colors.white : AppTheme.lightTextPrimary,
                      fontSize: 15,
                      fontWeight: FontWeight.bold,
                    ),
                  ),
                  const SizedBox(height: 8),
                  TextField(
                    controller: _apiKeyController,
                    obscureText: _obscureKey,
                    decoration: InputDecoration(
                      hintText: 'Leave blank to use server key',
                      prefixIcon: Icon(Icons.vpn_key_rounded, color: primaryColor),
                      suffixIcon: IconButton(
                        icon: Icon(_obscureKey ? Icons.visibility : Icons.visibility_off),
                        onPressed: () => setState(() => _obscureKey = !_obscureKey),
                      ),
                    ),
                  ),
                  const SizedBox(height: 18),
                  Row(
                    children: [
                      Expanded(
                        child: ElevatedButton.icon(
                          onPressed: _isTesting ? null : _saveAndTest,
                          icon: _isTesting
                              ? SizedBox(
                                  width: 16,
                                  height: 16,
                                  child: CircularProgressIndicator(strokeWidth: 2, color: onPrimaryText),
                                )
                              : Icon(Icons.save_rounded, size: 18, color: onPrimaryText),
                          label: Text(
                            _isTesting ? 'Testing...' : 'Save & Test',
                            style: TextStyle(color: onPrimaryText, fontWeight: FontWeight.bold),
                          ),
                          style: ElevatedButton.styleFrom(
                            backgroundColor: primaryColor,
                            padding: const EdgeInsets.symmetric(vertical: 13),
                            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                          ),
                        ),
                      ),
                      const SizedBox(width: 12),
                      Expanded(
                        child: OutlinedButton.icon(
                          onPressed: _isSyncing ? null : _syncNow,
                          icon: _isSyncing
                              ? SizedBox(
                                  width: 16,
                                  height: 16,
                                  child: CircularProgressIndicator(strokeWidth: 2, color: primaryColor),
                                )
                              : Icon(Icons.sync_rounded, size: 18, color: primaryColor),
                          label: Text(
                            _isSyncing ? 'Syncing...' : 'Sync Library',
                            style: TextStyle(color: primaryColor, fontWeight: FontWeight.bold),
                          ),
                          style: OutlinedButton.styleFrom(
                            side: BorderSide(color: primaryColor),
                            padding: const EdgeInsets.symmetric(vertical: 13),
                            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                          ),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  SizedBox(
                    width: double.infinity,
                    child: OutlinedButton.icon(
                      onPressed: () => AppUpdateChecker.checkAndPrompt(context, manual: true),
                      icon: Icon(Icons.system_update_rounded, size: 18, color: primaryColor),
                      label: Text(
                        'Check for APK Update (${AppVersionConfig.displayVersion})',
                        style: TextStyle(color: primaryColor, fontWeight: FontWeight.bold),
                      ),
                      style: OutlinedButton.styleFrom(
                        side: BorderSide(color: primaryColor),
                        padding: const EdgeInsets.symmetric(vertical: 13),
                        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
