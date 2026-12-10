from django.conf import settings
from django.contrib import admin
from django.urls import include, path

import uniauth_saml2_idp.urls
from uniauth_saml2_idp.views import ProcessMultiFactorView


class DummyMultiFactorView(ProcessMultiFactorView):
    """ second factor outcome driven by the tests
    """
    is_valid = False

    def multifactor_is_valid(self, request):
        return DummyMultiFactorView.is_valid


idp_urlpatterns = list(uniauth_saml2_idp.urls.urlpatterns) + [
    path('login/process_multi_factor/',
         DummyMultiFactorView.as_view(),
         name='saml_multi_factor'),
]

urlpatterns = [
    path('{}/'.format(getattr(settings, 'ADMIN_PATH', 'admin')),
         admin.site.urls),
    path('idp/', include((idp_urlpatterns, 'uniauth_saml2_idp',))),
]
