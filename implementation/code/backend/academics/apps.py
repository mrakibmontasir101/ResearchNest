from django.apps import AppConfig


class AcademicsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "academics"

    def ready(self):
        # Clear the cached search records whenever data shown in search changes.
        from django.db.models.signals import m2m_changed, post_delete, post_save

        from config.records import clear_records_cache

        watched = {'academics', 'social', 'applications', 'accounts'}

        def on_change(sender, **kwargs):
            if sender._meta.app_label in watched:
                clear_records_cache()

        post_save.connect(on_change, weak=False, dispatch_uid='records_cache_save')
        post_delete.connect(on_change, weak=False, dispatch_uid='records_cache_delete')
        m2m_changed.connect(lambda sender, **kw: clear_records_cache(), weak=False, dispatch_uid='records_cache_m2m')

