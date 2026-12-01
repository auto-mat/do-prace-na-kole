# -*- coding: utf-8 -*-
# Author: Hynek Hanke <hynek.hanke@auto-mat.cz>
#
# Copyright (C) 2012 o.s. Auto*Mat
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 2 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; if not, write to the Free Software
# Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  USA

"""Administrátorské rozhraní pro Do práce na kole"""

import pprint

from django.conf import settings

from admin_views.admin import AdminViews

try:
    from adminactions import actions as admin_actions, merge
except ImportError:
    pass

from adminfilters.filters import (
    AllValuesComboFilter,
    RelatedFieldCheckBoxFilter,
    RelatedFieldComboFilter,
)
from adminsortable2.admin import SortableAdminMixin, SortableInlineAdminMixin
from advanced_filters.admin import AdminAdvancedFiltersMixin
from avatar.templatetags.avatar_tags import avatar
from dbtemplates.models import Template as DbTemplate
from dbtemplates.admin import TemplateAdmin

from django import forms
from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import UserChangeForm
from django.contrib.sessions.models import Session
from django.db.models import Count, Sum, TextField, JSONField
from django.forms import Textarea
from django.shortcuts import redirect, get_object_or_404, render
from django.urls import reverse
from django.utils.html import format_html, format_html_join
from django.utils.safestring import mark_safe
from django.utils.translation import gettext_lazy as _

import drf_serpy as serpy

from allauth.account.models import EmailAddress

from rangefilter.filters import DateRangeFilterBuilder

from import_export.admin import ExportMixin, ImportExportMixin, ImportMixin

from import_export_celery.admin_actions import create_export_job_action

from isnull_filter import isnull_filter

from leaflet.admin import LeafletGeoAdmin, LeafletGeoAdminMixin

try:
    from massadmin.massadmin import mass_change_selected
except ImportError:
    pass

from modeltranslation.admin import TranslationAdmin, TranslationTabularInline

from nested_admin import NestedModelAdmin, NestedStackedInline, NestedTabularInline

from notifications.admin import AdminNotifyActionMixin

from polymorphic.admin import PolymorphicChildModelAdmin

from price_level import models as price_level_models

from related_admin import RelatedFieldAdmin

from rest_framework.authtoken.admin import TokenAdmin

from smmapdfs.actions import make_pdfsandwich
from smmapdfs.admin_abcs import PdfSandwichAdmin, PdfSandwichFieldAdmin

from stale_notifications.admin_mixins import StaleSyncMixin
from django_json_widget.widgets import JSONEditorWidget

from t_shirt_delivery.admin import PackageTransactionInline
from t_shirt_delivery.forms import PackageTransactionForm
from t_shirt_delivery.models import TShirtSize

from . import actions, models, resources, transaction_forms
from .admin_mixins import CityAdminMixin, FormRequestMixin, city_admin_mixin_generator
from .filters import (
    ActiveCityFilter,
    CampaignFilter,
    EmailFilter,
    HasReactionFilter,
    ICOFilter,
    PrimaryKeyInFilter,
    PSCFilter,
    campaign_filter_generator,
)
from .util import (
    Cache,
    CustomPaginator,
    register_challenge_serializer_base_cache_key_name,
    get_user_tokens,
)


def admin_links(args_generator):
    return format_html_join(
        # black
        mark_safe("<br/>"),
        '<a href="{}">{}</a>',
        args_generator,
    )


class PaymentInline(admin.TabularInline):
    model = models.Payment
    extra = 0
    form = transaction_forms.PaymentForm
    readonly_fields = [
        "order_id",
        "session_id",
        "trans_id",
        "error",
        "author",
        "updated_by",
    ]
    filter_horizontal = ("payu_ordered_product",)
    raw_id_fields = [
        # black
        "invoice",
        "user_attendance",
    ]
    formfield_overrides = {
        TextField: {"widget": Textarea(attrs={"rows": 4, "cols": 40})},
    }


class PaymentInlineUserAttendance(PaymentInline):
    fk_name = "user_attendance"


class UserActionTransactionInline(admin.TabularInline):
    model = models.UserActionTransaction
    extra = 0
    readonly_fields = ["user_attendance", "author", "updated_by"]
    form = transaction_forms.UserActionTransactionForm
    formfield_overrides = {
        TextField: {"widget": Textarea(attrs={"rows": 4, "cols": 40})},
    }


class TeamInline(admin.TabularInline):
    model = models.Team
    form = models.team.TeamAdminForm
    extra = 0
    readonly_fields = [
        "invitation_token",
    ]


class SubsidiaryInline(NestedTabularInline):
    model = models.Subsidiary
    extra = 0
    raw_id_fields = (
        "icon",
        "gallery",
    )


@admin.register(models.City)
class CityAdmin(LeafletGeoAdmin):
    list_display = (
        "name",
        "slug",
        "cyklistesobe_slug",
        "wp_slug",
        "id",
    )
    prepopulated_fields = {"slug": ("name",), "cyklistesobe_slug": ("name",)}
    list_filter = ("cityincampaign__campaign",)


@admin.register(models.CityInCampaign)
class CityInCampaignAdmin(RelatedFieldAdmin):
    list_display = (
        "name",
        "organizer",
        "organizer_url",
    )
    list_filter = (CampaignFilter,)
    actions = (
        make_pdfsandwich,
        actions.create_shape_files_for_cities,
        actions.build_table_and_create_shape_files_for_cities,
    )


@admin.register(models.CityInCampaignDiploma)
class CityInCampaignDiplomaAdmin(PdfSandwichAdmin):
    search_fields = (f"obj__city__name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",)


@admin.register(models.CityInCampaignDiplomaField)
class CityInCampaignDiplomaFieldAdmin(PdfSandwichFieldAdmin):
    list_filter = ("pdfsandwich_type__name",)


class DontValidateCompnayFieldsMixin(object):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "dic" in self.fields:
            self.fields["dic"].required = False
        if "ico" in self.fields:
            self.fields["ico"].required = False
        if "address_city" in self.fields:
            self.fields["address_city"].required = False
        if "address_psc" in self.fields:
            self.fields["address_psc"].required = False
        if "address_street_number" in self.fields:
            self.fields["address_street_number"].required = False
        if "address_street" in self.fields:
            self.fields["address_street"].required = False


class CompanyForm(DontValidateCompnayFieldsMixin, forms.ModelForm):
    allow_duplicate_ico = forms.BooleanField(
        # black
        label=_("Umožnit uložení duplicitního IČO"),
        required=False,
    )

    def clean(self):
        cleaned_data = super().clean()
        self.instance.allow_duplicate_ico = cleaned_data.get(
            "allow_duplicate_ico", False
        )
        return cleaned_data

    class Meta:
        model = models.Company
        fields = "__all__"
        error_messages = {
            "ico": {"stdnum_format": models.company.ICO_ERROR_MESSAGE},
            "dic": {"stdnum_format": models.company.DIC_ERROR_MESSAGE},
        }


try:

    class CompanyMergeForm(DontValidateCompnayFieldsMixin, merge.MergeForm):
        def full_clean(self):
            super().full_clean()
            if "address_psc" in self._errors:
                del self._errors["address_psc"]

except NameError:
    pass


class CompanyAdminInline(NestedTabularInline):
    raw_id_fields = ("administrated_company", "userprofile")
    extra = 0
    model = models.CompanyAdmin
    formfield_overrides = {
        TextField: {"widget": Textarea(attrs={"rows": 1, "cols": 30})},
    }


@admin.register(models.Company)
class CompanyAdmin(
    city_admin_mixin_generator("subsidiaries__city__in"),
    ImportExportMixin,
    NestedModelAdmin,
):
    list_display = (
        "name",
        "type",
        "subsidiaries_text",
        "ico",
        "dic",
        "address_street",
        "address_street_number",
        "address_recipient",
        "address_city",
        "address_psc",
        "id",
        "icon",
        "note",
    )
    inlines = [SubsidiaryInline, CompanyAdminInline]
    list_filter = [
        "type",
        "subsidiaries__teams__campaign",
        "subsidiaries__city",
        "active",
        ICOFilter,
    ]
    list_editable = ("note",)
    readonly_fields = [
        "subsidiary_links",
        "author",
        "updated_by",
    ]
    search_fields = (
        f"name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"address_street__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"address_street_number__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"address_recipient__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"address_city__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"address_psc__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"ico__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"dic__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
    )
    raw_id_fields = (
        "icon",
        "gallery",
    )
    list_max_show_all = 10000
    form = CompanyForm
    try:
        merge_form = CompanyMergeForm
    except NameError:
        pass
    resource_class = resources.CompanyResource
    actions = (
        actions.create_invoices,
        create_export_job_action,
    )

    def subsidiaries_text(self, obj):
        return " | ".join(
            ["%s" % (str(u)) for u in models.Subsidiary.objects.filter(company=obj)]
        )

    subsidiaries_text.short_description = _("Pobočky")

    def subsidiary_links(self, obj):
        return admin_links(
            [
                (reverse("admin:dpnk_subsidiary_change", args=(u.pk,)), str(u))
                for u in models.Subsidiary.objects.filter(company=obj)
            ]
        )

    subsidiary_links.short_description = _("Pobočky")


@admin.register(models.Subsidiary)
class SubsidiaryAdmin(
    AdminAdvancedFiltersMixin, CityAdminMixin, ImportExportMixin, admin.ModelAdmin
):
    list_display = (
        "id",
        "company",
        "address_recipient",
        "address_street",
        "address_street_number",
        "address_city",
        "city",
        "address_psc",
        "user_count",
        "team_count",
        "icon",
    )
    list_editable = ("address_psc",)
    inlines = [
        TeamInline,
    ]
    list_filter = (
        campaign_filter_generator("teams__campaign"),
        PSCFilter,
        "city",
        "active",
        ActiveCityFilter,
        PrimaryKeyInFilter,
    )
    search_fields = (
        f"address_recipient__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"company__name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"address_street__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"address_street_number__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"address_city__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"address_psc__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
    )
    advanced_filter_fields = (
        "company__name",
        "address_recipient",
        "address_street",
        "address_street_number",
        "address_city",
        "city",
        "address_psc",
    )
    raw_id_fields = (
        "company",
        "icon",
        "gallery",
    )
    list_max_show_all = 10000
    save_as = True

    readonly_fields = [
        "team_links",
    ]

    @property
    def resource_class(self):
        return resources.create_subsidiary_resource(
            models.Campaign.objects.values_list("slug", flat=True)
        )

    def get_queryset(self, request):
        self.campaign = request.subdomain
        self.filter_campaign = {}
        filter_campaign = request.GET.get("campaign", request.subdomain)
        if filter_campaign != "all":
            self.filter_campaign["campaign__slug"] = filter_campaign
        queryset = super().get_queryset(request)
        queryset = queryset.annotate(team_count=Count("teams", distinct=True))
        return queryset

    def team_count(self, obj):
        return obj.team_count

    team_count.short_description = _("Počet týmů ve všech kampaních")
    team_count.admin_order_field = "team_count"

    def user_count(self, obj):
        # TODO: Nejde řadit podle tohoto pole. Bylo by potřeba počet získat pomocí anotací, což je ale značně problematické.
        return (
            obj.teams.filter(**self.filter_campaign)
            .distinct()
            .aggregate(Sum("member_count"))["member_count__sum"]
        )

    user_count.short_description = _("Počet soutěžících ve vyfiltrované kampani")

    def team_links(self, obj):
        return admin_links(
            [
                (reverse("admin:dpnk_team_change", args=(u.pk,)), str(u))
                for u in models.Team.objects.filter(subsidiary=obj)
            ],
        )

    team_links.short_description = _("Týmy")


class QuestionInline(SortableInlineAdminMixin, admin.TabularInline):
    model = models.Question
    form = models.QuestionForm
    extra = 0


@admin.register(models.Competition)
class CompetitionAdmin(
    FormRequestMixin,
    CityAdminMixin,
    ImportExportMixin,
    RelatedFieldAdmin,
    SortableAdminMixin,
):
    list_display = (
        "name",
        "slug",
        "priority",
        "description",
        "competition_type",
        "competitor_type",
        "is_public",
        "public_answers",
        "show_results",
        "date_from",
        "date_to",
        "entry_after_beginning_days",
        "city_list",
        "sex",
        "commute_modes_list",
        "company__name",
        "competition_results_link",
        "questionnaire_results_link",
        "questionnaire_link",
        "draw_link",
        "get_competitors_count",
        "url",
        "id",
    )
    filter_horizontal = ("city",)
    search_fields = (
        f"name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"company__name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"slug__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
    )
    list_filter = (
        CampaignFilter,
        "city",
        "is_public",
        "public_answers",
        "show_results",
        "competitor_type",
        "competition_type",
        "commute_modes",
        isnull_filter("company", _("Není vnitrofiremní soutěž?")),
        "sex",
    )
    save_as = True
    actions = [actions.recalculate_competitions_results]
    inlines = [
        QuestionInline,
    ]
    prepopulated_fields = {"slug": ("name",)}
    list_max_show_all = 10000
    autocomplete_fields = ("company",)
    form = models.CompetitionForm

    def get_readonly_fields(self, request, obj=None):
        if request.user.has_perm("dpnk.can_edit_all_cities"):
            return [
                "competition_results_link",
                "questionnaire_results_link",
                "draw_link",
            ]
        return [
            "competition_results_link",
            "questionnaire_results_link",
            "url",
            "draw_link",
            "date_to",
            "date_from",
            "company",
            "public_answers",
            "is_public",
            "entry_after_beginning_days",
            "campaign",
        ]

    def competition_results_link(self, obj):
        if obj.slug:
            if hasattr(settings, "RTWBB_FRONTEND_APP_COMPETITION_RESULTS_URL"):
                return format_html(
                    '<a href="{}" target="_blank" rel="noopener noreferrer">výsledky</a>',
                    (settings.RTWBB_FRONTEND_APP_COMPETITION_RESULTS_URL),
                )
            else:
                return format_html(
                    '<a href="{}">výsledky</a>',
                    (
                        reverse(
                            "competition_results", kwargs={"competition_slug": obj.slug}
                        )
                    ),
                )

    competition_results_link.short_description = _("Výsledky soutěže")

    def questionnaire_results_link(self, obj):
        if obj.competition_type == "questionnaire" and obj.slug:
            return format_html(
                '<a href="{}">odpovědi</a>',
                (
                    reverse(
                        "admin_questionnaire_results",
                        kwargs={"competition_slug": obj.slug},
                    )
                ),
            )

    questionnaire_results_link.short_description = _("Odpovědi")

    def questionnaire_link(self, obj):
        if obj.competition_type == "questionnaire" and obj.slug:
            return format_html(
                '<a href="{}">dotazník</a>',
                (reverse("questionnaire", kwargs={"questionnaire_slug": obj.slug})),
            )

    questionnaire_link.short_description = _("Dotazník")

    def draw_link(self, obj):
        if (
            obj.competition_type == "frequency"
            and (obj.competitor_type == "team" or obj.competitor_type == "single_user")
            and obj.slug
        ):
            return format_html(
                '<a href="{}">losovani</a>',
                (reverse("admin_draw_results", kwargs={"competition_slug": obj.slug})),
            )

    draw_link.short_description = _("Losování")


class UserAttendanceForm(forms.ModelForm):
    class Meta:
        model = models.UserAttendance
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "t_shirt_size" in self.fields:
            if hasattr(self.instance, "campaign"):
                self.fields["t_shirt_size"].queryset = TShirtSize.objects.filter(
                    campaign=self.instance.campaign
                )

    def clean(self):
        if "team" in self.cleaned_data:  # if not in merge form
            new_team = self.cleaned_data["team"]

            if (
                self.instance.payment_status == "done"
                and new_team is None
                and self.instance.team is not None
            ):
                self.add_error(
                    "team",
                    _(
                        "Není možné odstranit tým učastníkovi kampaně, který již zaplatil"
                    ),
                )
        return super().clean()


class UserAttendanceInline(LeafletGeoAdminMixin, NestedTabularInline):
    model = models.UserAttendance
    form = UserAttendanceForm
    extra = 0
    list_max_show_all = 10000
    raw_id_fields = ("team", "discount_coupon")
    map_width = "200px"
    map_height = "200px"


class UserProfileForm(forms.ModelForm):
    class Meta:
        model = models.UserProfile
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["telephone"].required = False
        self.fields["sex"].required = False


class UserProfileAdminInline(NestedStackedInline):
    model = models.UserProfile
    form = UserProfileForm
    inlines = [UserAttendanceInline, CompanyAdminInline]
    filter_horizontal = ("administrated_cities",)
    fields = (
        "nickname",
        ("telephone", "telephone_opt_in"),
        ("sex", "age_group"),
        "occupation",
        ("language", "mailing_opt_in"),
        "note",
        ("default_rides_view"),
        ("mailing_id", "mailing_hash"),
        "gallery",
    )
    raw_id_fields = ("gallery",)


@admin.register(models.UserProfile)
class UserProfileAdmin(ImportExportMixin, NestedModelAdmin):
    form = UserProfileForm
    list_display = (
        "user",
        "__str__",
        "sex",
        "telephone",
        "language",
        "mailing_id",
        "note",
        "ecc_password",
        "ecc_email",
        "user_attendances_count",
        "occupation",
        "age_group",
    )
    inlines = (CompanyAdminInline,)
    list_filter = (
        campaign_filter_generator("userattendance_set__campaign"),
        "language",
        "sex",
        "userattendance_set__team__subsidiary__city",
        "userattendance_set__approved_for_team",
        "occupation",
        "age_group",
        "telephone_opt_in",
        "mailing_opt_in",
        "default_rides_view",
    )
    filter_horizontal = ("administrated_cities",)
    search_fields = [
        f"nickname__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"user__first_name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"user__last_name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"user__username__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"user__email__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"ecc_password__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"ecc_email__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
    ]
    readonly_fields = (
        "ecc_password",
        "ecc_email",
    )
    raw_id_fields = (
        "user",
        "occupation",
        "gallery",
    )
    actions = (actions.remove_mailing_id,)

    @property
    def resource_class(self):
        return resources.create_userprofile_resource(
            models.Campaign.objects.values_list("slug", flat=True)
        )

    def lookup_allowed(self, key, value):
        if key in ("userattendance_set__team__subsidiary__city__id__exact",):
            return True
        return super().lookup_allowed(key, value)

    def get_queryset(self, request):
        return models.UserProfile.objects.annotate(
            userattendance_count=Count("userattendance_set"),
        ).select_related(
            "occupation",
            "user",
        )

    def user_attendances_count(self, obj):
        return obj.userattendance_count

    user_attendances_count.admin_order_field = "userattendance_count"


admin.site.unregister(models.User)


class UserForm(UserChangeForm):
    class Meta:
        model = models.User
        exclude = []

    def clean_email(self):
        email = self.cleaned_data.get("email")
        username = self.cleaned_data.get("username")
        if (
            email
            and models.User.objects.filter(email__iexact=email)
            .exclude(username=username)
            .count()
        ):
            raise forms.ValidationError(_("Tento e-mail je již v systému použit."))
        return email

    def __init__(self, *args, **kwargs):
        ret_val = super().__init__(*args, **kwargs)
        self.fields["email"].required = True
        return ret_val


class EmailAddressAdminInline(NestedStackedInline):
    model = EmailAddress
    fields = ("verified", "email")
    extra = 0


@admin.register(models.User)
class UserAdmin(RelatedFieldAdmin, ImportExportMixin, NestedModelAdmin, UserAdmin):
    change_form_template = "admin/auth/user/change_form.html"
    inlines = (UserProfileAdminInline, EmailAddressAdminInline)
    form = UserForm
    list_display = (
        "username",
        "email",
        "email_verified",
        "first_name",
        "last_name",
        "userprofile__telephone",
        "date_joined",
        "is_active",
        "last_login",
        "userprofile_administrated_cities",
        "id",
    )
    search_fields = [
        f"first_name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"last_name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"username__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"email__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"userprofile__company_admin__administrated_company__name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
    ]
    list_filter = [
        "userprofile__userattendance_set__campaign",
        "is_staff",
        "is_superuser",
        "is_active",
        "groups",
        "userprofile__company_admin__company_admin_approved",
        isnull_filter("userprofile", _("Nemá uživatelský profil?")),
        "userprofile__sex",
        "userprofile__administrated_cities",
        EmailFilter,
    ]
    fieldsets = [
        (
            None,
            {
                "fields": [
                    ("username", "email", "password"),
                    ("first_name", "last_name"),
                    ("last_login", "date_joined"),
                ]
            },
        ),
        (
            _("Permissions"),
            {
                "fields": (
                    ("is_active", "is_staff", "is_superuser"),
                    "groups",
                    "user_permissions",
                ),
            },
        ),
    ]
    list_max_show_all = 10000

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        return queryset.select_related("userprofile")

    def userprofile_administrated_cities(self, obj):
        return ", ".join([str(c) for c in obj.userprofile.administrated_cities.all()])

    def email_verified(self, obj):
        email = obj.emailaddress_set.last()
        if email:
            return email.verified

    email_verified.boolean = True
    email_verified.short_description = _("E-mail ověřen")

    def get_urls(self):
        from django.urls import path

        urls = super().get_urls()
        my_urls = [
            path("<int:pk>/loginas/", self.admin_site.admin_view(self.loginas_view)),
        ]
        return my_urls + urls

    def loginas_view(self, request, pk):
        user = self.model.objects.get(pk=pk)
        if not user.is_active:
            messages.add_message(request, messages.INFO, _("Uživatel není aktivní."))
            return
        refresh_token, access_token = get_user_tokens(user.username)
        user_serializer = self.get_user_serializer(user)
        access_token["user"] = user_serializer.data
        return redirect(
            f"{settings.RTWBB_FRONTEND_APP_BASE_URL}login?refreshToken={refresh_token}&accessToken={access_token}&showUserNotifyMessage=true&restoreLoggedUser=true"
        )

    def get_user_serializer(self, data):
        class UserSerializer(serpy.Serializer):
            pk = serpy.IntField()
            username = serpy.StrField()
            email = serpy.StrField()
            first_name = serpy.StrField()
            last_name = serpy.StrField()

        return UserSerializer(data)


class TripAdminInline(admin.TabularInline):
    fields = (
        "date",
        "direction",
        "commute_mode",
        "source_application",
        "from_application",
        "source_id",
        "distance",
        "duration",
        "description",
    )
    raw_id_fields = (
        "user_attendance",
        "gallery",
    )
    extra = 0
    model = models.Trip


@admin.register(models.UserAttendance)
class UserAttendanceAdmin(
    StaleSyncMixin,
    AdminAdvancedFiltersMixin,
    AdminNotifyActionMixin,
    ImportExportMixin,
    city_admin_mixin_generator("team__subsidiary__city__in"),
    RelatedFieldAdmin,
    admin.ModelAdmin,
):
    list_display_links = (
        "id",
        "name_for_trusted",
        "userprofile__user__email",
    )
    list_display = (
        "id",
        "name_for_trusted",
        "userprofile__user__email",
        "userprofile__telephone",
        "distance",
        "team__name",
        "team__subsidiary",
        "team__subsidiary__city",
        "team__subsidiary__company",
        "approved_for_team",
        "campaign__name",
        "t_shirt_size__name",
        "t_shirt_size_updated",
        "payment_status",
        "representative_payment__pay_type",
        "representative_payment__status",
        "representative_payment__amount",
        "representative_payment_realized",
        "team__member_count",
        "frequency",
        "trip_length_total",
        "get_rides_count_denorm",
        "discount_coupon",
        "discount_coupon_used",
        "created",
        "updated",
        "last_sync_time",
    )
    list_filter = (
        CampaignFilter,
        ("team__subsidiary__city", RelatedFieldCheckBoxFilter),
        ("approved_for_team", AllValuesComboFilter),
        "t_shirt_size__name",
        "userprofile__user__is_active",
        "userprofile__mailing_opt_in",
        "userprofile__telephone_opt_in",
        "representative_payment__pay_type",
        "representative_payment__status",
        "representative_payment__amount",
        "payment_status",
        "team__subsidiary__company__organization_type",
        ("team__member_count", AllValuesComboFilter),
        (
            "transactions__packagetransaction__team_package__box__delivery_batch",
            RelatedFieldComboFilter,
        ),
        ("userprofile__sex", AllValuesComboFilter),
        "discount_coupon__coupon_type__name",
        "discount_coupon__discount",
        isnull_filter("voucher", _("Nemá přiřazené vouchery?")),
        isnull_filter("user_trips", _("Nemá žádné cesty?")),
        isnull_filter("team", _("Uživatel nemá zvolený tým?")),
    )
    advanced_filter_fields = (
        "campaign",
        "team__subsidiary__city",
        "approved_for_team",
        "t_shirt_size",
        "userprofile__user__is_active",
        "userprofile__mailing_opt_in",
        "userprofile__telephone_opt_in",
        "representative_payment__pay_type",
        "representative_payment__status",
        "representative_payment__amount",
        ("representative_payment_realized", _("Datum realizace platby")),
        "payment_status",
        "team__member_count",
        ("t_shirt_size__ship", _("Posílá se triko?")),
        "transactions__packagetransaction__team_package__box__delivery_batch",
        "team",
        "userprofile__sex",
        "discount_coupon__coupon_type__name",
        "discount_coupon__discount",
        "team__subsidiary__company__name",
    )
    raw_id_fields = ("userprofile", "team", "discount_coupon")
    search_fields = (
        f"userprofile__nickname__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"userprofile__user__first_name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"userprofile__user__last_name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"userprofile__user__username__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"userprofile__user__email__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"team__name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"team__subsidiary__address_street__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"team__subsidiary__address_psc__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"team__subsidiary__address_recipient__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"team__subsidiary__address_city__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"team__subsidiary__company__name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
    )
    readonly_fields = (
        "avatar_large",
        "user_link",
        "userprofile__user__email",
        "created",
        "updated",
        "payment_status",
        "discount_coupon_used",
    )
    exclude = (
        "track",
        "dont_want_insert_track",
    )
    actions = (
        actions.update_mailing,
        actions.approve_am_payment,
        actions.recalculate_results,
        actions.show_distance,
        actions.assign_vouchers,
        actions.touch_items,
        actions.send_notifications,
        make_pdfsandwich,
        create_export_job_action,
    )
    form = UserAttendanceForm
    inlines = [
        PaymentInlineUserAttendance,
        PackageTransactionInline,
        UserActionTransactionInline,
        TripAdminInline,
    ]
    list_max_show_all = 10000
    list_per_page = 100
    resource_class = resources.UserAttendanceResource

    def avatar_large(self, obj):
        return avatar(obj.userprofile.user, 150)

    def user_link(self, obj):
        return format_html(
            '<a href="{}">{}</a>',
            reverse("admin:auth_user_change", args=(obj.userprofile.user.pk,)),
            obj.userprofile.user,
        )

    user_link.short_description = _("Uživatel")

    def representative_payment_realized(self, obj):
        if obj.discount_coupon:
            realized = obj.discount_coupon_used
        else:
            realized = (
                obj.representative_payment.realized
                if obj.representative_payment
                else None
            )
        return realized

    # representative_payment_realized.short_description = _("Datum realizace platby")

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        return queryset.select_related(
            "team__subsidiary__city",
            "team__subsidiary__company",
            "t_shirt_size__campaign",
        ).defer(
            "track",
            "userprofile__user__password",
        )


@admin.register(models.Team)
class TeamAdmin(ImportExportMixin, RelatedFieldAdmin):
    list_display = (
        "name",
        "subsidiary",
        "subsidiary__city",
        "subsidiary__company",
        "member_count",
        "paid_member_count",
        "campaign",
        "get_length",
        "get_frequency",
        "id",
    )
    search_fields = [
        f"name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"subsidiary__address_street__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"subsidiary__company__name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
    ]
    list_filter = [
        CampaignFilter,
        "subsidiary__city",
        "member_count",
        "paid_member_count",
    ]
    list_max_show_all = 10000
    raw_id_fields = [
        "subsidiary",
        "icon",
    ]
    actions = (
        actions.touch_items,
        make_pdfsandwich,
    )
    form = models.team.TeamAdminForm

    readonly_fields = [
        "members",
        "invitation_token",
        "member_count",
        "paid_member_count",
        "author",
        "updated_by",
        "link_to_gallery",
    ]

    def link_to_gallery(self, obj):
        link = reverse("admin:photologue_gallery_change", args=[obj.gallery.id])
        return format_html('<a href="{link}">team photos</a>', link=link)

    def members(self, obj):
        return admin_links(
            [
                (
                    reverse("admin:dpnk_userattendance_change", args=(u.pk,)),
                    "%s - %s" % (u, u.approved_for_team),
                )
                for u in obj.users.all()
            ],
        )

    members.short_description = _("Členové")

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        return queryset.select_related("campaign", "subsidiary__company")


class TransactionChildAdmin(PolymorphicChildModelAdmin):
    base_model = models.Transaction
    raw_id_fields = ("user_attendance",)
    readonly_fields = ("author", "created", "updated_by")


class PaymentChildAdmin(TransactionChildAdmin):
    form = transaction_forms.PaymentForm


class PackageTransactionChildAdmin(TransactionChildAdmin):
    readonly_fields = ["created", "author", "updated_by", "t_shirt_size"]
    form = PackageTransactionForm


class UserActionTransactionChildAdmin(TransactionChildAdmin):
    form = transaction_forms.UserActionTransactionForm


@admin.register(models.Payment)
class PaymentAdmin(ImportExportMixin, RelatedFieldAdmin):
    list_display = (
        "id",
        "user_attendance",
        "created",
        "realized",
        "status",
        "session_id",
        "trans_id",
        "amount",
        "pay_type",
        "error",
        "order_id",
        "author",
        "invoice",
        "user_attendance__team__subsidiary__company__name",
    )
    search_fields = (
        f"user_attendance__userprofile__nickname__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"user_attendance__userprofile__user__first_name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"user_attendance__userprofile__user__last_name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"user_attendance__userprofile__user__username__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"session_id__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"trans_id__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"order_id__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"user_attendance__team__subsidiary__company__name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
    )
    list_filter = [
        campaign_filter_generator("user_attendance__campaign"),
        "status",
        "error",
        "pay_type",
    ]
    raw_id_fields = (
        "user_attendance",
        "invoice",
    )
    readonly_fields = ("author", "created", "updated_by")
    list_max_show_all = 10000
    form = transaction_forms.PaymentForm


class ChoiceInline(SortableInlineAdminMixin, admin.TabularInline):
    model = models.Choice
    extra = 3


@admin.register(models.ChoiceType)
class ChoiceTypeAdmin(SortableAdminMixin, admin.ModelAdmin):
    list_display = ("name", "competition", "universal")
    inlines = [ChoiceInline]
    list_filter = (
        campaign_filter_generator("competition__campaign"),
        "competition",
    )
    save_as = True


class AnswerForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "instance" in kwargs and kwargs["instance"]:
            self.fields["choices"].queryset = models.Choice.objects.filter(
                choice_type__question=kwargs["instance"].question
            )
        else:
            self.fields["choices"].queryset = models.Choice.objects.filter(
                choice_type__question__competition__campaign__slug=self.request.subdomain
            )


@admin.register(models.Answer)
class AnswerAdmin(FormRequestMixin, ImportExportMixin, RelatedFieldAdmin):
    list_display = (
        "user_attendance",
        "user_attendance__userprofile__user__email",
        "points_given",
        "question__competition",
        "comment",
        "str_choices_ids",
        "str_choices",
        "attachment_url",
        "comment",
        "question__text",
    )
    search_fields = (
        f"user_attendance__userprofile__nickname__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"user_attendance__userprofile__user__first_name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"user_attendance__userprofile__user__last_name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"user_attendance__userprofile__user__email__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"question__text__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"question__name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"question__competition__name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"user_attendance__team__subsidiary__company__name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
    )
    list_filter = (
        campaign_filter_generator("question__competition__campaign"),
        HasReactionFilter,
        "question__competition__city",
        "question__competition",
    )
    filter_horizontal = ("choices",)
    list_max_show_all = 100000
    raw_id_fields = ("user_attendance", "question")
    save_as = True
    resource_class = resources.AnswerResource
    form = AnswerForm

    def attachment_url(self, obj):
        if obj.attachment:
            return format_html(
                "<a href='{}'>{}</a>", obj.attachment.url, obj.attachment
            )

    actions = (create_export_job_action,)


@admin.register(models.Question)
class QuestionAdmin(
    FormRequestMixin,
    city_admin_mixin_generator("competition__city__in"),
    ImportExportMixin,
    AdminViews,
    admin.ModelAdmin,
):
    admin_views = ((_("Spravovat otázky"), "/admin/questions"),)

    form = models.QuestionForm
    list_display = (
        "__str__",
        "text",
        "question_type",
        "order",
        "date",
        "competition",
        "choice_type",
        "answers_link",
        "id",
    )
    ordering = (
        "order",
        "date",
    )
    list_filter = (
        campaign_filter_generator("competition__campaign"),
        "competition__city",
        "competition",
    )
    search_fields = (
        f"text__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"competition__name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
    )
    save_as = True

    readonly_fields = [
        "choices",
        "answers_link",
    ]

    def choices(self, obj):
        return mark_safe(
            "<br/>".join([choice.text for choice in obj.choice_type.choices.all()])
            + '<br/><a href="%s">edit</a>'
            % reverse("admin:dpnk_choicetype_change", args=(obj.choice_type.pk,)),
        )

    def answers_link(self, obj):
        if obj.pk:
            return format_html(
                '<a href="{}?question={}">{}</a>',
                reverse("admin_answers"),
                _("vyhodnocení odpovědí"),
                obj.pk,
            )


class GpxFileInline(LeafletGeoAdminMixin, admin.TabularInline):
    model = models.GpxFile
    raw_id_fields = (
        "user_attendance",
        "trip",
    )
    readonly_fields = (
        "author",
        "created",
        "updated_by",
    )
    exclude = ("ecc_last_upload",)
    extra = 0


@admin.register(models.Trip)
class TripAdmin(CityAdminMixin, ExportMixin, RelatedFieldAdmin, LeafletGeoAdmin):
    paginator = CustomPaginator
    show_full_result_count = False
    queryset_city_param = "user_attendance__team__subsidiary__city__in"
    list_display = (
        "user_attendance__name_for_trusted",
        "date",
        "direction",
        "commute_mode",
        "source_application",
        "source_id",
        "distance",
        "id",
    )
    search_fields = (
        f"user_attendance__userprofile__nickname__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"user_attendance__userprofile__user__first_name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"user_attendance__userprofile__user__last_name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"user_attendance__userprofile__user__username__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"user_attendance__userprofile__user__email__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"user_attendance__team__subsidiary__company__name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
    )
    raw_id_fields = (
        "user_attendance",
        "gallery",
    )
    list_filter = (
        campaign_filter_generator("user_attendance__campaign"),
        "direction",
        "commute_mode",
        ("date", DateRangeFilterBuilder()),
        "user_attendance__team__subsidiary__city",
        "source_application",
        "user_attendance__payment_status",
    )
    readonly_fields = ("created", "author", "updated_by")
    actions = (actions.show_distance_trips,)
    list_max_show_all = 100000
    resource_class = resources.TripResource
    save_as = True
    list_per_page = 100

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        return queryset.select_related(
            # black
            "commute_mode",
            "user_attendance__userprofile__user",
        ).only(
            "commute_mode__name",
            "commute_mode__name_cs",
            "commute_mode__name_en",
            "commute_mode__name_dsnkcs",
            "date",
            "direction",
            "distance",
            "source_application",
            "source_id",
            "user_attendance",
            "user_attendance__team",
            "user_attendance__userprofile__nickname",
            "user_attendance__userprofile__user__email",
            "user_attendance__userprofile__user__first_name",
            "user_attendance__userprofile__user__last_name",
            "user_attendance__userprofile__user__username",
        )


@admin.register(models.CompetitionResult)
class CompetitionResultAdmin(ImportExportMixin, admin.ModelAdmin):
    list_display = (
        "id",
        "user_attendance",
        "team",
        "subsidiary",
        "company",
        "result",
        "result_divident",
        "result_divisor",
        "competition",
        "created",
        "updated",
    )
    list_filter = (
        campaign_filter_generator("competition__campaign"),
        "competition",
    )
    search_fields = (
        f"user_attendance__userprofile__nickname__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"user_attendance__userprofile__user__first_name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"user_attendance__userprofile__user__last_name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"user_attendance__userprofile__user__username__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"user_attendance__userprofile__user__email__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"team__name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"competition__name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
    )
    raw_id_fields = ("user_attendance", "team")
    resource_class = resources.AdminCompetitionResultResource


@admin.register(models.Occupation)
class OccupationAdmin(ImportExportMixin, SortableAdminMixin, admin.ModelAdmin):
    list_display = ("name",)


class PhaseInline(admin.TabularInline):
    model = models.Phase
    extra = 0


class PriceLevelInline(admin.TabularInline):
    readonly_fields = ("created", "author", "updated_by")
    model = price_level_models.PriceLevel
    extra = 0


class CityInCampaignInline(admin.TabularInline):
    model = models.CityInCampaign
    extra = 0


class TShirtSizeInline(SortableInlineAdminMixin, TranslationTabularInline):
    model = TShirtSize
    extra = 0


@admin.register(models.CampaignType)
class CampaignTypeAdmin(TranslationAdmin, admin.ModelAdmin):
    list_display = (
        "name",
        "slug",
    )
    formfield_overrides = {
        JSONField: {"widget": JSONEditorWidget},
    }


@admin.register(models.Campaign)
class CampaignAdmin(
    ImportExportMixin,
    TranslationAdmin,
    SortableAdminMixin,
    admin.ModelAdmin,
):
    list_display = (
        "year",
        "campaign_type",
        "slug",
        "slug_identifier",
        "mailing_list_id",
        "previous_campaign",
        "minimum_rides_base",
        "minimum_percentage",
        "trip_plus_distance",
        "mailing_list_enabled",
    )
    fieldsets = (
        (
            "Basic settings",
            {
                "fields": (
                    "campaign_type",
                    "year",
                    "slug",
                    "slug_identifier",
                    "main_color",
                    "previous_campaign",
                    "sitetree_postfix",
                    "language_prefixes",
                    "description",
                ),
            },
        ),
        (
            "Communications",
            {
                "fields": (
                    "email_footer",
                    "mailing_list_id",
                    "mailing_list_type",
                    "mailing_list_enabled",
                ),
            },
        ),
        (
            "Sign up and payment",
            {
                "fields": (
                    "extra_agreement_text",
                    "benefitial_admission_fee",
                    "benefitial_admission_fee_company",
                    "free_entry_cases_html",
                    "invoice_sequence_number_first",
                    "invoice_sequence_number_last",
                    "club_membership_integration",
                ),
            },
        ),
        (
            "Trip entry",
            {
                "fields": (
                    "days_active",
                    "tracks",
                    "recreational",
                    "show_application_links",
                    "minimum_rides_base",
                    "minimum_percentage",
                    "trip_plus_distance",
                ),
            },
        ),
        (
            "Teams",
            {
                "fields": ("max_team_members",),
            },
        ),
        (
            "Diplomas",
            {
                "fields": (
                    "sandwich_type",
                    "team_diploma_sandwich_type",
                    "city_in_campaign_diploma_sandwich_type",
                ),
            },
        ),
        (
            "Packages and t-shirts",
            {
                "fields": (
                    "tracking_number_first",
                    "tracking_number_last",
                    "package_height",
                    "package_width",
                    "package_depth",
                    "package_max_count",
                    "package_weight",
                ),
            },
        ),
        (
            "External API",
            {
                "fields": ("wp_api_date_from",),
            },
        ),
    )
    inlines = [
        TShirtSizeInline,
        PhaseInline,
        CityInCampaignInline,
        PriceLevelInline,
    ]
    readonly_fields = (
        "name",
        "city_count",
    )
    save_as = True

    def city_count(self, obj):
        return obj.cityincampaign_set.count()


@admin.register(models.CompanyAdmin)
class CompanyAdminAdmin(
    ImportExportMixin,
    city_admin_mixin_generator("administrated_company__subsidiaries__city__in"),
    RelatedFieldAdmin,
):
    list_display = [
        "userprofile__user",
        "userprofile__user__email",
        "userprofile",
        "userprofile__user__first_name",
        "userprofile__user__last_name",
        "userprofile__telephone",
        "company_admin_approved",
        "administrated_company__name",
        "can_confirm_payments",
        "will_pay_opt_in",
        "note",
        "motivation_company_admin",
        "campaign",
    ]
    list_filter = [
        CampaignFilter,
        "company_admin_approved",
        isnull_filter("userattendance", _("Nemá účast v kampani?")),
        "administrated_company__subsidiaries__city",
    ]
    search_fields = [
        f"administrated_company__name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"userprofile__nickname__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"userprofile__user__first_name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"userprofile__user__last_name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"userprofile__user__username__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"userprofile__user__email__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
    ]
    raw_id_fields = ["userprofile"]
    list_max_show_all = 100000
    actions = (actions.update_mailing_coordinator,)
    resource_class = resources.CompanyAdminResource

    def lookup_allowed(self, key, value):
        if key in ("administrated_company__subsidiaries__city__id__exact",):
            return True
        return super().lookup_allowed(key, value)


class InvoiceForm(forms.ModelForm):
    class Meta:
        model = models.Invoice
        fields = "__all__"
        widgets = {
            "note": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if "sequence_number" in self.fields:
            self.fields["sequence_number"].required = False


@admin.register(models.Invoice)
class InvoiceAdmin(StaleSyncMixin, ExportMixin, RelatedFieldAdmin):
    list_display = [
        "company",
        "exposure_date",
        "payback_date",
        "paid_date",
        "variable_symbol",
        "total_amount",
        "payments_count",
        "invoice_pdf_url",
        "invoice_xml_url",
        "fakturoid_invoice_url_link",
        "campaign",
        "sequence_number",
        "order_number",
        "company_ico",
        "company_dic",
        "company_pais_benefitial_fee",
        "company_address_street",
        "note",
        "company_admin_telephones",
        "company_admin_emails",
    ]
    list_editable = ("note",)
    readonly_fields = [
        "created",
        "author",
        "updated_by",
        "payments_count",
    ]
    raw_id_fields = [
        "company",
    ]
    list_filter = [
        CampaignFilter,
        isnull_filter("paid_date", _("Nezaplacené faktury")),
        "company_pais_benefitial_fee",
        isnull_filter("fio_payments"),
    ]
    search_fields = [
        f"company__name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"variable_symbol__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"company_ico__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"company_dic__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"sequence_number__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"total_amount__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
    ]
    inlines = [PaymentInline]
    actions = [
        actions.mark_invoices_paid,
        actions.invoice_pdf_batch_download,
        actions.invoice_xml_batch_download,
        actions.send_invoice_notifications,
    ]
    list_max_show_all = 10000
    form = InvoiceForm
    resource_class = resources.InvoiceResource

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        return queryset.annotate(
            payments_count=Count("payment_set"),
        )

    def get_changelist_form(self, request, **kwargs):
        return InvoiceForm

    def invoice_pdf_url(self, obj):
        if obj.invoice_pdf:
            return format_html("<a href='{}'>invoice.pdf</a>", obj.invoice_pdf.url)

    def invoice_xml_url(self, obj):
        if obj.invoice_xml:
            return format_html("<a href='{}'>invoice.xml</a>", obj.invoice_xml.url)

    def fakturoid_invoice_url_link(self, obj):
        if obj.fakturoid_invoice_url:
            return format_html(
                "<a href='{}'>{}</a>",
                obj.fakturoid_invoice_url,
                _("Fakturoid faktura"),
            )

    def has_change_permission(self, request, obj=None):
        date_from_create_invoices = settings.FAKTUROID["date_from_create_invoices"]
        if (
            obj is not None
            and date_from_create_invoices
            and obj.generate_fakturoid_invoice
        ):
            return False
        return super().has_change_permission(request, obj=obj)


@admin.register(models.Voucher)
class VoucherAdmin(ImportExportMixin, admin.ModelAdmin):
    list_display = ("id", "voucher_type1", "token", "user_attendance", "campaign")
    raw_id_fields = ("user_attendance",)
    search_fields = (
        f"user_attendance__userprofile__user__first_name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"user_attendance__userprofile__user__last_name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"user_attendance__userprofile__user__username__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"user_attendance__userprofile__nickname__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"user_attendance__userprofile__user__email__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
    )
    list_filter = [
        CampaignFilter,
        "voucher_type",
        isnull_filter("user_attendance", _("Nemá účast v kampani")),
    ]
    actions = (make_pdfsandwich,)

    def save_model(self, request, obj, form, change):
        voucher = models.Voucher.objects.filter(id=obj.id)
        if voucher:
            user_attendance = voucher[0].user_attendance
            if user_attendance and obj.user_attendance is None and obj.pk:
                # Delete REST API cache
                cache = Cache(
                    key=f"{register_challenge_serializer_base_cache_key_name}"
                    f"{user_attendance.userprofile.id}:{voucher[0].campaign.slug}"
                )
                if cache.data:
                    del cache.data
        super().save_model(request, obj, form, change)


@admin.register(models.VoucherType)
class VoucherTypeAdmin(ImportMixin, admin.ModelAdmin):
    list_display = ("id", "name", "teaser_img")


@admin.register(models.VoucherPDF)
class VoucherPDFAdmin(PdfSandwichAdmin):
    search_fields = (
        f"obj__user_attendance__userprofile__user__email__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"obj__user_attendance__userprofile__nickname__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"obj__user_attendance__userprofile__user__first_name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"obj__user_attendance__userprofile__user__last_name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"obj__user_attendance__userprofile__user__username__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
    )


@admin.register(models.VoucherPDFField)
class VoucherPDFFieldAdmin(PdfSandwichFieldAdmin):
    pass


@admin.register(models.LandingPageIcon)
class LandingPageIconAdmin(ImportExportMixin, admin.ModelAdmin):
    list_display = ("role", "file", "min_frequency", "max_frequency")
    list_editable = ("min_frequency", "max_frequency")


@admin.register(models.CommuteMode)
class CommuteModeAdmin(
    SortableAdminMixin, TranslationAdmin
):  # ImportExportMixin was removed, because it prevented ordering
    list_display = (
        "name",
        "slug",
        "does_count",
        "eco",
    )


@admin.register(Session)
class SessionAdmin(admin.ModelAdmin):
    def _session_data(self, obj):
        return pprint.pformat(obj.get_decoded()).replace("\n", "<br>\n")

    _session_data.allow_tags = True
    list_display = ["session_key", "_session_data", "expire_date"]
    readonly_fields = ["_session_data"]
    search_fields = (f"session_key__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",)
    date_hierarchy = "expire_date"


TokenAdmin.raw_id_fields = ("user",)
TokenAdmin.search_fields = (
    f"user__email__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
    f"user__first_name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
    f"user__last_name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
    f"user__username__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
    f"key__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
)


# register all adminactions
try:
    admin.site.add_action(admin_actions.merge)
    # This is fix for massadmin not adding itself automatically
    admin.site.add_action(mass_change_selected)
except NameError:
    pass


@admin.register(models.Diploma)
class DiplomaAdmin(PdfSandwichAdmin):
    search_fields = (
        f"obj__userprofile__user__first_name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
        f"obj__userprofile__user__last_name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",
    )


@admin.register(models.DiplomaField)
class DiplomaFieldAdmin(PdfSandwichFieldAdmin):
    list_filter = ("pdfsandwich_type__name",)


@admin.register(models.TeamDiploma)
class TeamDiplomaAdmin(PdfSandwichAdmin):
    search_fields = (f"obj__name__{settings.ADMIN_SEARCH_FIELD_LOOKUP}",)


@admin.register(models.TeamDiplomaField)
class TeamDiplomaFieldAdmin(PdfSandwichFieldAdmin):
    pass


@admin.register(models.CompanyType)
class CompanyTypeAdmin(admin.ModelAdmin):
    pass


admin.site.unregister(DbTemplate)


@admin.register(DbTemplate)
class TemplateAdmin(ImportExportMixin, TemplateAdmin):
    change_form_template = "admin/dbtemplates/template/change_form.html"
    formfield_overrides = {
        JSONField: {"widget": JSONEditorWidget},
    }

    def get_urls(self):
        from django.urls import path

        return [
            path(
                "<path:object_id>/preview/",
                self.admin_site.admin_view(self.preview_view),
                name="dbtemplates_template_preview",
            ),
            *super().get_urls(),
        ]

    def preview_view(self, request, object_id):
        obj = get_object_or_404(DbTemplate, pk=object_id)
        return render(request, obj.name, obj.template_preview_context_variables)
