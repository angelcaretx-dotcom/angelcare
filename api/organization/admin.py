from django.contrib import admin
from django.core.exceptions import PermissionDenied
from django.template.response import TemplateResponse
from django.urls import path
from django.views.decorators.cache import never_cache

from accounts.admin_base import AngelCareModelAdmin

from . import launch
from .models import Organization


@admin.register(Organization)
class OrganizationAdmin(AngelCareModelAdmin):
    list_display = ("legal_name", "phone", "email", "service_area", "ein", "updated_at")
    readonly_fields = ("id", "created_at", "updated_at")

    def has_add_permission(self, request):
        # Practical singleton: one Organization record for now (see
        # models.py docstring for why this isn't a hard DB constraint).
        if Organization.objects.exists():
            return False
        return super().has_add_permission(request)

    def has_delete_permission(self, request, obj=None):
        # The organization record should never simply disappear.
        return False

    def get_urls(self):
        return [
            path("launch/", self.admin_site.admin_view(never_cache(self.launch_view)),
                 name="organization_launch_checklist"),
            path("guide/", self.admin_site.admin_view(self.guide_view), name="organization_guide"),
        ] + super().get_urls()

    def guide_view(self, request):
        """The office guide (ADR 0048): how a request becomes a paid ride. Any staff member can read it."""
        return TemplateResponse(request, "admin/organization/guide.html", {
            **self.admin_site.each_context(request), "opts": self.model._meta,
            "title": "Office guide: from a new request to a paid ride",
            "can_quote": request.user.has_perm("billing.add_quote"),
            "can_bill": request.user.has_perm("billing.add_invoice"),
            # Online payments (ADR 0050): the guide links the payment pages only for those who can open them.
            "can_see_payments": request.user.has_perm("billing.view_payment"),
        })

    def launch_view(self, request):
        """The launch checklist (ADR 0045): superusers, since it spans every area."""
        if not request.user.is_superuser:
            raise PermissionDenied
        from trips.standing import texas_today

        items = launch.checklist(request.user, texas_today())
        areas = {}
        for item in items:
            areas.setdefault(item.area, []).append(item)
        return TemplateResponse(request, "admin/organization/launch.html", {
            **self.admin_site.each_context(request), "opts": self.model._meta, "title": "Launch checklist",
            "areas": areas.items(), "todo": sum(i.state == launch.TODO for i in items),
            "done": sum(i.state == launch.DONE for i in items),
            "manual": sum(i.state == launch.MANUAL for i in items),
        })
