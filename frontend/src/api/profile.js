import api from "./client";

export async function fetchProfile(role) {
  const { data } = await api.get(`/${role}/profile`);
  return data;
}

export async function updateProfile(role, payload) {
  const { data } = await api.patch(`/${role}/profile`, payload);
  return data;
}
