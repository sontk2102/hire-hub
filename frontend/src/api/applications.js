import api from "./client";

function cleanParams(params) {
  return Object.fromEntries(
    Object.entries(params).filter(
      ([, value]) => value !== undefined && value !== null && value !== "",
    ),
  );
}

export async function applyToJob(jobId, coverLetter) {
  const { data } = await api.post(`/jobs/${jobId}/applications`, {
    cover_letter: coverLetter?.trim() || null,
  });
  return data;
}

export async function fetchMyApplications(params = {}) {
  const { data } = await api.get("/candidate/applications", {
    params: cleanParams(params),
  });
  return data;
}

export async function withdrawApplication(id) {
  await api.delete(`/candidate/applications/${id}`);
}

export async function fetchAppliedJobIds() {
  const { data } = await api.get("/candidate/applied-job-ids");
  return data;
}

export async function saveJob(jobId) {
  const { data } = await api.post(`/jobs/${jobId}/save`);
  return data;
}

export async function unsaveJob(jobId) {
  await api.delete(`/jobs/${jobId}/save`);
}

export async function fetchSavedJobs(params = {}) {
  const { data } = await api.get("/candidate/saved-jobs", {
    params: cleanParams(params),
  });
  return data;
}

export async function fetchSavedJobIds() {
  const { data } = await api.get("/candidate/saved-job-ids");
  return data;
}

export async function fetchJobApplications(jobId, params = {}) {
  const { data } = await api.get(`/company/jobs/${jobId}/applications`, {
    params: cleanParams(params),
  });
  return data;
}

export async function fetchCompanyApplication(id) {
  const { data } = await api.get(`/company/applications/${id}`);
  return data;
}

export async function updateApplicationStatus(id, status) {
  const { data } = await api.patch(`/applications/${id}/status`, { status });
  return data;
}

export async function fetchCompanyDashboard() {
  const { data } = await api.get("/company/dashboard");
  return data;
}

export async function fetchCandidateDashboard() {
  const { data } = await api.get("/candidate/dashboard");
  return data;
}

export async function fetchCvMetadata() {
  const { data } = await api.get("/candidate/cv");
  return data;
}

export async function uploadCv(file) {
  const formData = new FormData();
  formData.append("file", file);
  const { data } = await api.post("/candidate/cv", formData, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return data;
}

export async function deleteCv() {
  await api.delete("/candidate/cv");
}

async function downloadPdf(path, filename) {
  const { data } = await api.get(path, { responseType: "blob" });
  const url = URL.createObjectURL(data);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename || "cv.pdf";
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

export function downloadOwnCv(filename) {
  return downloadPdf("/candidate/cv/download", filename);
}

export function downloadApplicantCv(applicationId, filename) {
  return downloadPdf(
    `/company/applications/${applicationId}/cv`,
    filename || "cv-ung-vien.pdf",
  );
}

export function apiErrorMessage(error, fallback) {
  const detail = error?.response?.data?.detail;
  return typeof detail === "string" ? detail : fallback;
}
