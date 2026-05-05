import { MongoClient } from 'mongodb';

// Module-level client cache — reused across warm serverless invocations
// to avoid creating a new TCP connection on every request.
let cachedClient = null;

async function getCollection() {
  if (!cachedClient) {
    const uri = process.env.MONGODB_URI;
    if (!uri) {
      throw new Error(
        'MONGODB_URI environment variable is not set. ' +
        'Add it in Vercel → Project → Settings → Environment Variables.'
      );
    }
    cachedClient = new MongoClient(uri, {
      serverSelectionTimeoutMS: 5000,
      maxPoolSize: 1, // single connection per serverless instance
    });
    await cachedClient.connect();
  }

  const dbName   = process.env.ZAMBIA_DATABASE_NAME   || 'jobs_zambia';
  const collName = process.env.ZAMBIA_COLLECTION_NAME || 'ScrapedJobs';
  return cachedClient.db(dbName).collection(collName);
}

const PROJECTION = {
  _id:             0,
  title:           1,
  employer:        1,
  location:        1,
  employment_type: 1,
  category:        1,
  salary_text:     1,
  posted_date:     1,
  closing_date:    1,
  application_url: 1,
  updated_at:      1,
  created_at:      1,
  last_checked_at: 1,
};

export default async function handler(req, res) {
  // Allow cross-origin requests (needed when the frontend is on a custom domain)
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Methods', 'GET, OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type');

  if (req.method === 'OPTIONS') {
    return res.status(200).end();
  }

  if (req.method !== 'GET') {
    return res.status(405).json({ error: 'Method not allowed' });
  }

  try {
    const collection = await getCollection();
    const jobs = await collection.find({}, { projection: PROJECTION }).toArray();

    res.setHeader('Cache-Control', 's-maxage=300, stale-while-revalidate=60');
    return res.status(200).json({ jobs, fetchedAt: new Date().toISOString() });
  } catch (err) {
    console.error('[api/jobs] MongoDB error:', err.message);
    return res.status(500).json({ error: 'Failed to fetch jobs from MongoDB.', detail: err.message });
  }
}
