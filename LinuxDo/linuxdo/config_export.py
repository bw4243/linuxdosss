"""Configuration and permission export utilities.

Provides functionality to export system configuration and user permissions
for backup and auditing purposes.
"""

import json
import os
from datetime import datetime
from typing import Dict, Any, List
import logging

try:
    from .structured_logging import get_logger
    log = get_logger(__name__)
except ImportError:
    log = logging.getLogger(__name__)


class ConfigExporter:
    """Export system configuration and permissions."""
    
    def __init__(self):
        """Initialize config exporter."""
        pass
    
    def export_site_configs(self) -> Dict[str, Any]:
        """Export all site configurations.
        
        Returns:
            Dict containing site configurations
        """
        try:
            from .multi_site_manager import MultiSiteManager
            
            manager = MultiSiteManager()
            configs = manager.get_all_site_configs()
            
            return {
                'timestamp': datetime.now().isoformat(),
                'type': 'site_configs',
                'data': configs
            }
        except Exception as e:
            log.exception(f"Failed to export site configs: {e}")
            return {
                'timestamp': datetime.now().isoformat(),
                'type': 'site_configs',
                'error': str(e),
                'data': {}
            }
    
    def export_user_permissions(self) -> Dict[str, Any]:
        """Export all user permissions.
        
        Returns:
            Dict containing user permissions
        """
        try:
            from .permission_manager import PermissionManager
            from .user_manager import UserManager
            
            perm_manager = PermissionManager()
            user_manager = UserManager()
            
            # Get all users
            result = user_manager.list_users(page=1, limit=1000)  # Get all users
            users = result['users']
            
            # Build permissions export
            permissions = []
            for user in users:
                user_sites = perm_manager.get_user_sites(user['id'])
                permissions.append({
                    'user_id': user['id'],
                    'username': user['username'],
                    'role': user['role'],
                    'allowed_sites': user_sites,
                    'is_active': user['is_active']
                })
            
            return {
                'timestamp': datetime.now().isoformat(),
                'type': 'user_permissions',
                'data': permissions
            }
        except Exception as e:
            log.exception(f"Failed to export user permissions: {e}")
            return {
                'timestamp': datetime.now().isoformat(),
                'type': 'user_permissions',
                'error': str(e),
                'data': []
            }
    
    def export_system_config(self) -> Dict[str, Any]:
        """Export system configuration (non-sensitive parts).
        
        Returns:
            Dict containing system configuration
        """
        try:
            from .config import cfg
            
            # Export non-sensitive configuration
            config_data = {
                'environment': cfg.environment,
                'web_ui_port': cfg.web_ui_port,
                'scrape_interval_minutes': cfg.scrape_interval_minutes,
                'max_new_items_per_run': cfg.max_new_items_per_run,
                'ai_backend': cfg.ai_backend,
                'relevance_threshold': cfg.relevance_threshold,
                'ai_model_name': cfg.ai_model_name,
                'ai_temperature': cfg.ai_temperature,
                'ai_timeout_seconds': cfg.ai_timeout_seconds,
                'ai_reply_enabled': cfg.ai_reply_enabled,
                'ai_reply_interval_minutes': cfg.ai_reply_interval_minutes,
                'ai_reply_min_reply_length': cfg.ai_reply_min_reply_length,
                'notify_channel': cfg.notify_channel,
                'enable_summary_notification': cfg.enable_summary_notification,
                'email_enabled': cfg.email_enabled,
                'auto_read_hours': cfg.auto_read_hours,
                'api_rate_limit_per_minute': cfg.api_rate_limit_per_minute,
                'db_connection_pool_size': cfg.db_connection_pool_size,
                'export_max_records': cfg.export_max_records
            }
            
            return {
                'timestamp': datetime.now().isoformat(),
                'type': 'system_config',
                'data': config_data
            }
        except Exception as e:
            log.exception(f"Failed to export system config: {e}")
            return {
                'timestamp': datetime.now().isoformat(),
                'type': 'system_config',
                'error': str(e),
                'data': {}
            }
    
    def export_all(self) -> Dict[str, Any]:
        """Export all configuration and permissions.
        
        Returns:
            Dict containing all exports
        """
        return {
            'export_timestamp': datetime.now().isoformat(),
            'site_configs': self.export_site_configs(),
            'user_permissions': self.export_user_permissions(),
            'system_config': self.export_system_config()
        }
    
    def export_to_file(self, file_path: str, export_type: str = 'all') -> bool:
        """Export configuration to a JSON file.
        
        Args:
            file_path: Path to save the export file
            export_type: Type of export ('all', 'sites', 'permissions', 'system')
        
        Returns:
            True if export successful
        """
        try:
            # Determine what to export
            if export_type == 'all':
                data = self.export_all()
            elif export_type == 'sites':
                data = self.export_site_configs()
            elif export_type == 'permissions':
                data = self.export_user_permissions()
            elif export_type == 'system':
                data = self.export_system_config()
            else:
                raise ValueError(f"Invalid export type: {export_type}")
            
            # Create directory if needed
            os.makedirs(os.path.dirname(file_path) or '.', exist_ok=True)
            
            # Write to file
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            
            log.info(f"Exported {export_type} configuration to {file_path}")
            return True
            
        except Exception as e:
            log.exception(f"Failed to export to file {file_path}: {e}")
            return False


class ConfigImporter:
    """Import system configuration and permissions."""
    
    def __init__(self):
        """Initialize config importer."""
        pass
    
    def import_from_file(self, file_path: str) -> Dict[str, Any]:
        """Import configuration from a JSON file.
        
        Args:
            file_path: Path to the import file
        
        Returns:
            Import result summary
        """
        try:
            if not os.path.exists(file_path):
                return {
                    'success': False,
                    'error': 'File not found'
                }
            
            # Read file
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            results = {
                'success': True,
                'imported': []
            }
            
            # Import site configs if present
            if 'site_configs' in data:
                site_result = self._import_site_configs(data['site_configs'].get('data', {}))
                results['imported'].append({
                    'type': 'site_configs',
                    'result': site_result
                })
            
            # Import user permissions if present
            if 'user_permissions' in data:
                perm_result = self._import_user_permissions(data['user_permissions'].get('data', []))
                results['imported'].append({
                    'type': 'user_permissions',
                    'result': perm_result
                })
            
            log.info(f"Imported configuration from {file_path}")
            return results
            
        except Exception as e:
            log.exception(f"Failed to import from file {file_path}: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def _import_site_configs(self, configs: Dict[str, Any]) -> Dict[str, Any]:
        """Import site configurations.
        
        Args:
            configs: Site configurations to import
        
        Returns:
            Import result
        """
        try:
            from .multi_site_manager import MultiSiteManager
            
            manager = MultiSiteManager()
            success = manager.save_all_site_configs(configs)
            
            if success:
                # Reload to apply changes
                manager.reload_configs()
            
            return {
                'success': success,
                'count': len(configs)
            }
        except Exception as e:
            log.exception(f"Failed to import site configs: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def _import_user_permissions(self, permissions: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Import user permissions.
        
        Args:
            permissions: User permissions to import
        
        Returns:
            Import result
        """
        try:
            from .permission_manager import PermissionManager
            
            perm_manager = PermissionManager()
            
            imported_count = 0
            for perm in permissions:
                user_id = perm.get('user_id')
                allowed_sites = perm.get('allowed_sites', [])
                
                if user_id:
                    success = perm_manager.set_user_sites(user_id, allowed_sites)
                    if success:
                        imported_count += 1
            
            return {
                'success': True,
                'count': imported_count,
                'total': len(permissions)
            }
        except Exception as e:
            log.exception(f"Failed to import user permissions: {e}")
            return {
                'success': False,
                'error': str(e)
            }


# Convenience functions

def export_config_to_json(output_path: str = None, export_type: str = 'all') -> str:
    """Export configuration to JSON file.
    
    Args:
        output_path: Optional output path (defaults to timestamped file)
        export_type: Type of export ('all', 'sites', 'permissions', 'system')
    
    Returns:
        Path to exported file
    """
    if output_path is None:
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        output_path = f"./data/exports/config_export_{timestamp}.json"
    
    exporter = ConfigExporter()
    success = exporter.export_to_file(output_path, export_type)
    
    if success:
        return output_path
    else:
        raise RuntimeError(f"Failed to export configuration to {output_path}")


def import_config_from_json(input_path: str) -> Dict[str, Any]:
    """Import configuration from JSON file.
    
    Args:
        input_path: Path to import file
    
    Returns:
        Import result summary
    """
    importer = ConfigImporter()
    return importer.import_from_file(input_path)
