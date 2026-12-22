import api from "./client";

function cleanParams(params) {
  return Object.fromEntries(
    Object.entries(params).filter(
      ([, value]) => value !== undefined && value !== null && value !== "",
    ),
  );
}

export async function fetchJobs(params = {}) {
  const { data } = await api.get("/jobs", { params: cleanParams(params) });
  return data;
}

export async function fetchJob(id) {
  const { data } = await api.get(`/jobs/${id}`);
  return data;
}

export async function fetchSkills() {
  const { data } = await api.get("/skills");
  return data;
}

export async function fetchCompanyJobs(params = {}) {
  const { data } = await api.get("/company/jobs", {
    params: cleanParams(params),
  });
  return data;
}

export async function fetchCompanyJob(id) {
  const { data } = await api.get(`/company/jobs/${id}`);
  return data;
}

export async function createJob(payload) {
  const { data } = await api.post("/jobs", payload);
  return data;
}

export async function updateJob(id, payload) {
  const { data } = await api.patch(`/jobs/${id}`, payload);
  return data;
}

export async function deleteJob(id) {
  await api.delete(`/jobs/${id}`);
}
