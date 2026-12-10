import re

from unittest import mock

from django.conf import settings
from django.test import override_settings
from django.urls import reverse

from uniauth_saml2_idp.models import ServiceProvider
from uniauth_saml2_idp.processors.base import BaseProcessor
from .base import *
from .urls_mfa import DummyMultiFactorView


@override_settings(ROOT_URLCONF='tests.urls_mfa')
class TestMultiFactorAgreement(BaseTestRP):
    """ the SAML Response must be released only after every required
        step (multifactor, user agreement) and only once
    """

    def setUp(self):
        super().setUp()
        self._add_sp_md()
        settings.SAML_DISALLOW_UNDEFINED_SP = True
        self._add_sp()
        self.sp = ServiceProvider.objects.first()
        self.user = self._get_superuser_user()
        self.client.logout()
        self.login_data = dict(username='admin', password='admin')
        self.mfa_url = reverse('uniauth_saml2_idp:saml_multi_factor')
        self.agr_url = reverse('uniauth_saml2_idp:saml_user_agreement')
        self.agr_data = dict(confirm=1, dont_show_again=0)
        DummyMultiFactorView.is_valid = False

    def _set_agreement_screen(self, value):
        self.sp.agreement_screen = value
        self.sp.save()

    def _has_saml_response(self, response):
        return bool(re.findall(samlresponse_form_regexp,
                               response.content.decode()))

    def _first_factor_login(self):
        """ SP AuthnRequest + username/password, returns the response
            of the login process view, without following redirects
        """
        url, data, session_id = self._get_sp_authn_request()
        self.client.post(url, data, follow=True)
        login_response = self.client.post(login_url, data=self.login_data)
        assert login_response.status_code == 302
        return self.client.get(login_response['Location'])

    @mock.patch.object(BaseProcessor, 'enable_multifactor', return_value=True)
    def test_agreement_before_mfa_releases_nothing(self, mocked):
        self._set_agreement_screen(1)
        response = self._first_factor_login()
        assert response.status_code == 302
        assert response['Location'] == self.mfa_url

        # skip MFA, go straight to the user agreement
        response = self.client.get(self.agr_url)
        assert response.status_code == 403
        assert not self._has_saml_response(response)

        response = self.client.post(self.agr_url, data=self.agr_data)
        assert response.status_code == 403
        assert not self._has_saml_response(response)

    @mock.patch.object(BaseProcessor, 'enable_multifactor', return_value=True)
    def test_agreement_disabled_before_mfa_releases_nothing(self, mocked):
        self._set_agreement_screen(0)
        response = self._first_factor_login()
        assert response['Location'] == self.mfa_url

        response = self.client.post(self.agr_url, data=self.agr_data)
        assert response.status_code == 403
        assert not self._has_saml_response(response)

    @mock.patch.object(BaseProcessor, 'enable_multifactor', return_value=True)
    def test_mfa_failed_releases_nothing(self, mocked):
        self._set_agreement_screen(1)
        self._first_factor_login()

        response = self.client.get(self.mfa_url)
        assert response.status_code == 403
        assert not self._has_saml_response(response)

        response = self.client.post(self.agr_url, data=self.agr_data,
                                    follow=True)
        assert not self._has_saml_response(response)

    @mock.patch.object(BaseProcessor, 'enable_multifactor', return_value=True)
    def test_mfa_without_agreement_releases_once(self, mocked):
        self._set_agreement_screen(0)
        self._first_factor_login()
        DummyMultiFactorView.is_valid = True

        response = self.client.get(self.mfa_url)
        assert response.status_code == 200
        assert self._has_saml_response(response)

        # replay
        response = self.client.get(self.mfa_url)
        assert not self._has_saml_response(response)
        response = self.client.post(self.agr_url, data=self.agr_data)
        assert not self._has_saml_response(response)

    @mock.patch.object(BaseProcessor, 'enable_multifactor', return_value=True)
    def test_mfa_and_agreement_releases_once(self, mocked):
        self._set_agreement_screen(1)
        self._first_factor_login()
        DummyMultiFactorView.is_valid = True

        response = self.client.get(self.mfa_url)
        assert response.status_code == 302
        assert response['Location'] == self.agr_url

        response = self.client.get(self.agr_url)
        assert response.status_code == 200
        assert 'has requested the following informations' in response.content.decode()

        response = self.client.post(self.agr_url, data=self.agr_data)
        assert response.status_code == 200
        assert self._has_saml_response(response)

        # replay
        response = self.client.post(self.agr_url, data=self.agr_data)
        assert response.status_code == 403
        assert not self._has_saml_response(response)

    def test_agreement_without_mfa_releases_once(self):
        self._set_agreement_screen(1)
        response = self._first_factor_login()
        assert response.status_code == 302
        assert response['Location'] == self.agr_url

        response = self.client.post(self.agr_url, data=self.agr_data)
        assert response.status_code == 200
        assert self._has_saml_response(response)

        # replay
        response = self.client.post(self.agr_url, data=self.agr_data)
        assert response.status_code == 403
        assert not self._has_saml_response(response)

    def test_no_steps_releases_once(self):
        self._set_agreement_screen(0)
        response = self._first_factor_login()
        assert response.status_code == 200
        assert self._has_saml_response(response)

        response = self.client.post(self.agr_url, data=self.agr_data)
        assert response.status_code == 403
        assert not self._has_saml_response(response)
