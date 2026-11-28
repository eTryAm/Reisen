"use client";

import * as React from "react";
import {
  AlertTriangle,
  Briefcase,
  Home,
  LogOut,
  MapPin,
  Phone,
  Plus,
  RefreshCw,
  Shield,
  ShieldAlert,
  Star,
  Trash2,
  User,
} from "lucide-react";
import { Button } from "@/components/ui/Button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";
import { LoadingSpinner } from "@/components/ui/LoadingSpinner";
import { Modal } from "@/components/ui/Modal";
import { SOSModal } from "@/components/shared/SOSModal";
import { AccountSecurityCard } from "@/components/auth/AccountSecurityCard";
import { extractApiErrorMessage } from "@/hooks/useGeography";
import { useLogout } from "@/hooks/useAuth";
import {
  useAddEmergencyContact,
  useDeleteEmergencyContact,
  useDeletePassengerAccount,
  useDeleteSavedLocation,
  useEmergencyContacts,
  useGeocodeAddress,
  usePassengerProfile,
  usePlacesAutocomplete,
  useSavedLocations,
  useSaveLocation,
  useUpdatePassengerProfile,
} from "@/hooks/usePassenger";
import { AutocompletePrediction, SavedLocationType } from "@/types";

export default function PassengerProfilePage() {
  const logout = useLogout();
  const profileQuery = usePassengerProfile();
  const updateProfile = useUpdatePassengerProfile();
  const deleteAccount = useDeletePassengerAccount();

  const savedLocationsQuery = useSavedLocations();
  const saveLocation = useSaveLocation();
  const deleteSavedLocation = useDeleteSavedLocation();
  const geocodeAddress = useGeocodeAddress();

  const contactsQuery = useEmergencyContacts();
  const addContact = useAddEmergencyContact();
  const deleteContact = useDeleteEmergencyContact();

  // Personal details form state
  const [fullName, setFullName] = React.useState("");
  const [email, setEmail] = React.useState("");
  const [gender, setGender] = React.useState("");
  const [dob, setDob] = React.useState("");

  React.useEffect(() => {
    const p = profileQuery.data;
    if (!p) return;
    setFullName(p.full_name || "");
    setEmail(p.email || "");
    setGender(p.gender || "");
    setDob(p.date_of_birth ? p.date_of_birth.slice(0, 10) : "");
  }, [profileQuery.data]);

  // Saved Places form state
  const [locType, setLocType] = React.useState<SavedLocationType>("home");
  const [locLabel, setLocLabel] = React.useState("Home");
  const [locAddress, setLocAddress] = React.useState("");
  const [locLat, setLocLat] = React.useState("12.9716");
  const [locLng, setLocLng] = React.useState("77.5946");
  const [locPlaceId, setLocPlaceId] = React.useState<string | null>(null);
  const [locFocused, setLocFocused] = React.useState(false);

  const locAutocomplete = usePlacesAutocomplete(
    locFocused ? locAddress : ""
  );

  // Emergency contacts form state
  const [newContactName, setNewContactName] = React.useState("");
  const [newContactPhone, setNewContactPhone] = React.useState("");
  const [newContactRelation, setNewContactRelation] = React.useState("");

  // Modals
  const [sosModalOpen, setSosModalOpen] = React.useState(false);
  const [deleteModalOpen, setDeleteModalOpen] = React.useState(false);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    await updateProfile.mutateAsync({
      full_name: fullName.trim() || null,
      email: email.trim() || null,
      gender: gender.trim() || null,
      date_of_birth: dob
        ? dob.includes("T")
          ? dob
          : `${dob}T00:00:00Z`
        : null,
    });
  };

  const handleSelectPlacePrediction = async (pred: AutocompletePrediction) => {
    setLocFocused(false);
    setLocAddress(pred.description);
    setLocPlaceId(pred.place_id);
    if (pred.latitude != null && pred.longitude != null) {
      setLocLat(String(pred.latitude));
      setLocLng(String(pred.longitude));
      return;
    }
    const geo = await geocodeAddress.mutateAsync(pred.description);
    setLocAddress(geo.formatted_address || pred.description);
    setLocLat(String(geo.latitude));
    setLocLng(String(geo.longitude));
  };

  const handleSaveLocation = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!locAddress.trim()) return;
    await saveLocation.mutateAsync({
      label:
        locType === "home"
          ? "Home"
          : locType === "work"
          ? "Work"
          : locLabel.trim() || "Saved Place",
      location_type: locType,
      address: locAddress.trim(),
      latitude: Number(locLat),
      longitude: Number(locLng),
      place_id: locPlaceId,
    });
    setLocAddress("");
    setLocPlaceId(null);
  };

  const handleAddContact = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newContactName.trim() || !newContactPhone.trim()) return;
    await addContact.mutateAsync({
      name: newContactName.trim(),
      mobile_number: newContactPhone.trim(),
      relationship: newContactRelation.trim() || "Family",
    });
    setNewContactName("");
    setNewContactPhone("");
    setNewContactRelation("");
  };

  const profile = profileQuery.data;
  const savedLocations = savedLocationsQuery.data ?? [];
  const contacts = contactsQuery.data ?? [];

  return (
    <div className="page-container max-w-3xl py-8 space-y-6">
      {/* Profile Summary Header */}
      {profileQuery.isLoading ? (
        <Card>
          <CardContent className="py-10">
            <LoadingSpinner label="Loading your profile..." />
          </CardContent>
        </Card>
      ) : profileQuery.isError ? (
        <Card className="border-red-200 bg-red-50/40">
          <CardContent className="flex flex-wrap items-center justify-between gap-4 p-6">
            <div className="flex items-start gap-3">
              <AlertTriangle className="mt-0.5 h-5 w-5 text-status-error" />
              <div>
                <p className="text-sm font-semibold text-text-primary">
                  Failed to load profile
                </p>
                <p className="text-xs text-text-secondary">
                  {extractApiErrorMessage(profileQuery.error)}
                </p>
              </div>
            </div>
            <Button
              size="sm"
              variant="outline"
              onClick={() => profileQuery.refetch()}
              leftIcon={<RefreshCw className="h-3.5 w-3.5" />}
            >
              Retry
            </Button>
          </CardContent>
        </Card>
      ) : (
        <Card>
          <CardContent className="flex flex-col items-start justify-between gap-4 p-6 sm:flex-row sm:items-center">
            <div className="flex items-center gap-4">
              <div className="flex h-16 w-16 items-center justify-center rounded-full bg-brand-100 text-brand-600">
                <User className="h-8 w-8" />
              </div>
              <div>
                <h1 className="text-xl font-bold text-text-primary">
                  {profile?.full_name || "Reisen Rider"}
                </h1>
                <p className="flex items-center gap-1.5 text-sm text-text-secondary">
                  <Phone className="h-3.5 w-3.5" />
                  {profile?.mobile_number || profile?.email || "Add mobile below"}
                </p>
                <div className="mt-1 flex items-center gap-3 text-xs text-text-muted">
                  <span>{profile?.total_rides ?? 0} rides</span>
                  <span className="inline-flex items-center gap-1 font-medium text-amber-600">
                    <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-500" />
                    {(profile?.rating_average ?? 5).toFixed(1)}
                  </span>
                </div>
              </div>
            </div>
            <Button
              variant="outline"
              onClick={logout}
              leftIcon={<LogOut className="h-4 w-4" />}
            >
              Log out
            </Button>
          </CardContent>
        </Card>
      )}

      {/* Personal Details Form */}
      <Card>
        <CardHeader>
          <CardTitle>Personal Details</CardTitle>
          <CardDescription>
            Keep your contact information up to date for ride receipts.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSaveProfile} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <Input
                label="Full Name"
                placeholder="Your full name"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
              />
              <Input
                label="Email Address"
                type="email"
                placeholder="you@example.com"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
              <div className="space-y-1.5">
                <label className="block text-sm font-medium text-text-primary">
                  Gender
                </label>
                <select
                  value={gender}
                  onChange={(e) => setGender(e.target.value)}
                  className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
                >
                  <option value="">Prefer not to say</option>
                  <option value="female">Female</option>
                  <option value="male">Male</option>
                  <option value="non_binary">Non-binary</option>
                </select>
              </div>
              <Input
                label="Date of Birth"
                type="date"
                value={dob}
                onChange={(e) => setDob(e.target.value)}
              />
            </div>

            <div className="flex justify-end">
              <Button type="submit" isLoading={updateProfile.isPending}>
                Save Changes
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      <AccountSecurityCard
        mobileNumber={profile?.mobile_number}
        roleLabel="ride calls & SOS alerts"
      />

      {/* Saved Places Manager */}
      <Card id="saved-places">
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <MapPin className="h-5 w-5 text-brand-500" />
            Saved Places
          </CardTitle>
          <CardDescription>
            Save Home, Work, or frequent destinations for one-tap booking.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          {savedLocationsQuery.isLoading ? (
            <LoadingSpinner size="sm" label="Loading saved places..." />
          ) : savedLocations.length > 0 ? (
            <div className="divide-y divide-surface-border rounded-xl border border-surface-border">
              {savedLocations.map((loc) => (
                <div
                  key={loc.id}
                  className="flex items-center justify-between gap-3 p-4"
                >
                  <div className="flex items-start gap-3 min-w-0">
                    <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-600">
                      {loc.location_type === "home" ? (
                        <Home className="h-4 w-4" />
                      ) : loc.location_type === "work" ? (
                        <Briefcase className="h-4 w-4" />
                      ) : (
                        <MapPin className="h-4 w-4" />
                      )}
                    </div>
                    <div className="min-w-0">
                      <p className="text-sm font-semibold text-text-primary">
                        {loc.label}
                      </p>
                      <p className="truncate text-xs text-text-secondary">
                        {loc.address}
                      </p>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => deleteSavedLocation.mutate(loc.id)}
                    className="rounded-lg p-2 text-text-muted hover:bg-red-50 hover:text-status-error"
                    aria-label={`Delete ${loc.label}`}
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-text-muted">
              No saved places yet. Add your Home or Work address below.
            </p>
          )}

          <form
            onSubmit={handleSaveLocation}
            className="space-y-3 rounded-xl bg-surface-secondary p-4"
          >
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1.5">
                <label className="block text-xs font-medium text-text-primary">
                  Type
                </label>
                <select
                  value={locType}
                  onChange={(e) => {
                    const next = e.target.value as SavedLocationType;
                    setLocType(next);
                    if (next === "home") setLocLabel("Home");
                    else if (next === "work") setLocLabel("Work");
                    else setLocLabel("");
                  }}
                  className="h-10 w-full rounded-lg border border-surface-border bg-surface-primary px-3 text-sm focus-ring"
                >
                  <option value="home">Home (replaces existing)</option>
                  <option value="work">Work (replaces existing)</option>
                  <option value="other">Custom Place</option>
                </select>
              </div>
              {locType === "other" && (
                <Input
                  label="Custom Label"
                  placeholder="Gym, Parents House..."
                  value={locLabel}
                  onChange={(e) => setLocLabel(e.target.value)}
                  required
                />
              )}
            </div>

            <div className="relative">
              <Input
                label="Address (search or enter)"
                placeholder="Search Indiranagar, Koramangala..."
                value={locAddress}
                onFocus={() => setLocFocused(true)}
                onBlur={() => setTimeout(() => setLocFocused(false), 180)}
                onChange={(e) => setLocAddress(e.target.value)}
                required
              />
              {locFocused &&
                (locAutocomplete.data?.predictions?.length ?? 0) > 0 && (
                  <div className="absolute left-0 right-0 top-full z-20 mt-1 max-h-48 overflow-y-auto rounded-xl border border-surface-border bg-white shadow-hover">
                    {locAutocomplete.data!.predictions.map((pred) => (
                      <button
                        key={pred.place_id}
                        type="button"
                        onMouseDown={() => handleSelectPlacePrediction(pred)}
                        className="flex w-full items-start gap-2 border-b border-surface-border/60 px-3 py-2 text-left text-xs last:border-0 hover:bg-surface-secondary"
                      >
                        <MapPin className="mt-0.5 h-3.5 w-3.5 shrink-0 text-brand-500" />
                        <span>{pred.description}</span>
                      </button>
                    ))}
                  </div>
                )}
            </div>

            <div className="grid gap-3 sm:grid-cols-3">
              <Input
                label="Latitude"
                type="number"
                step="0.000001"
                value={locLat}
                onChange={(e) => setLocLat(e.target.value)}
                required
              />
              <Input
                label="Longitude"
                type="number"
                step="0.000001"
                value={locLng}
                onChange={(e) => setLocLng(e.target.value)}
                required
              />
              <div className="flex items-end">
                <Button
                  type="submit"
                  className="w-full"
                  isLoading={saveLocation.isPending}
                  leftIcon={<Plus className="h-4 w-4" />}
                >
                  Save Place
                </Button>
              </div>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Safety, SOS & Emergency Contacts */}
      <Card id="safety">
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Shield className="h-5 w-5 text-brand-500" />
            Safety &amp; Emergency Contacts
          </CardTitle>
          <CardDescription>
            Manage trusted contacts and access emergency SOS logging.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          {/* SOS Test / Emergency Info Card */}
          <div className="flex flex-col justify-between gap-4 rounded-xl border border-red-200 bg-red-50/50 p-4 sm:flex-row sm:items-center">
            <div className="space-y-1">
              <p className="text-sm font-bold text-text-primary">
                Emergency SOS &amp; National Helpline (112)
              </p>
              <p className="text-xs text-text-secondary">
                Logs an SOS incident to the Reisen safety system. In an active
                emergency, always dial <strong>112</strong> directly.
              </p>
            </div>
            <Button
              variant="destructive"
              size="sm"
              onClick={() => setSosModalOpen(true)}
              leftIcon={<ShieldAlert className="h-4 w-4" />}
              className="shrink-0"
            >
              Trigger / Test SOS
            </Button>
          </div>

          {contactsQuery.isLoading ? (
            <LoadingSpinner size="sm" label="Loading emergency contacts..." />
          ) : contacts.length > 0 ? (
            <div className="divide-y divide-surface-border rounded-xl border border-surface-border">
              {contacts.map((contact) => (
                <div
                  key={contact.id}
                  className="flex items-center justify-between p-4"
                >
                  <div>
                    <p className="text-sm font-semibold text-text-primary">
                      {contact.name}
                      {contact.relationship && (
                        <span className="ml-2 text-xs font-normal text-text-muted">
                          ({contact.relationship})
                        </span>
                      )}
                    </p>
                    <p className="text-xs text-text-secondary">
                      {contact.mobile_number}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      contact.id && deleteContact.mutate(contact.id)
                    }
                    className="rounded-lg p-2 text-text-muted hover:bg-red-50 hover:text-status-error"
                    aria-label="Remove contact"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-text-muted">
              No emergency contacts added yet.
            </p>
          )}

          <form
            onSubmit={handleAddContact}
            className="grid gap-3 rounded-xl bg-surface-secondary p-4 sm:grid-cols-4"
          >
            <Input
              placeholder="Contact name"
              value={newContactName}
              onChange={(e) => setNewContactName(e.target.value)}
              required
            />
            <Input
              placeholder="+919876501234"
              value={newContactPhone}
              onChange={(e) => setNewContactPhone(e.target.value)}
              required
            />
            <Input
              placeholder="Relationship"
              value={newContactRelation}
              onChange={(e) => setNewContactRelation(e.target.value)}
            />
            <Button
              type="submit"
              variant="secondary"
              isLoading={addContact.isPending}
              leftIcon={<Plus className="h-4 w-4" />}
            >
              Add Contact
            </Button>
          </form>
        </CardContent>
      </Card>

      {/* Account Management */}
      <Card className="border-red-200">
        <CardHeader>
          <CardTitle className="text-base text-status-error">
            Account Management
          </CardTitle>
          <CardDescription>
            Sign out or permanently deactivate your Reisen passenger account.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap items-center justify-between gap-3">
          <Button
            variant="outline"
            onClick={logout}
            leftIcon={<LogOut className="h-4 w-4" />}
          >
            Sign Out
          </Button>
          <Button
            variant="destructive"
            onClick={() => setDeleteModalOpen(true)}
            leftIcon={<Trash2 className="h-4 w-4" />}
          >
            Delete Account
          </Button>
        </CardContent>
      </Card>

      {/* Delete Account Confirmation Modal */}
      <Modal
        open={deleteModalOpen}
        onOpenChange={setDeleteModalOpen}
        title="Delete Passenger Account"
        description="This will deactivate your account and cancel any active ride requests."
      >
        <div className="space-y-4">
          <p className="text-sm text-text-secondary">
            Are you sure you want to delete your Reisen account? Historical
            ride receipts are retained for regulatory compliance, but you will
            be signed out immediately.
          </p>
          <div className="flex justify-end gap-3">
            <Button
              variant="outline"
              onClick={() => setDeleteModalOpen(false)}
            >
              Keep Account
            </Button>
            <Button
              variant="destructive"
              onClick={() => deleteAccount.mutate()}
              isLoading={deleteAccount.isPending}
            >
              Confirm Delete Account
            </Button>
          </div>
        </div>
      </Modal>

      <SOSModal open={sosModalOpen} onOpenChange={setSosModalOpen} />
    </div>
  );
}
