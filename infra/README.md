# Hosting the trivia server

The public site serves the files in `dist/` at `https://trivia.tinkernorth.com`. The app reads `/v1/catalog.json`. Google Play and the app link to `/privacy/`. Provisioning these resources and publishing the bundle require the owner's approval and AWS account.

## Origin and distribution

1. Create the S3 bucket `trivia.tinkernorth.com` in the chosen hosting region. Use Bucket owner enforced object ownership and enable all four Block Public Access settings. Leave S3 website hosting and server access logging disabled.
2. Request an ACM certificate covering `trivia.tinkernorth.com` in `us-east-1`. Add its DNS validation CNAME and leave it in place for renewal.
3. Create a CloudFront distribution. Use the regional S3 bucket REST endpoint as its origin, with an empty origin path. Create an S3 origin access control (OAC), choose **Sign requests** and attach it. Set the alternate domain name to `trivia.tinkernorth.com`, select the validated certificate and enable HTTPS redirection. Set the default root object to `index.html`.
4. On the default behavior allow GET and HEAD. Choose a cache policy with minimum TTL 0, default TTL 300 and maximum TTL 31536000 seconds. Use the path as the cache key and omit query strings, cookies and viewer headers. This lets S3's per-object cache directives control freshness. Leave CloudFront standard and real-time access logging disabled. The privacy policy promises the publisher keeps no record of content requests. If that changes, revise the policy and its effective date before publishing it.
5. Attach the TinkerNorth response headers policy to this behavior. The full configuration is in [cloudfront-response-headers-policy.json](cloudfront-response-headers-policy.json). If the account already has `tinkernorth-security-headers`, reuse the matching policy. Otherwise create a custom response headers policy with those values. It supplies HSTS, framing, referrer, MIME, cross-origin opener and content security headers. These pages serve their own fonts and load no third-party scripts.
6. Create a CloudFront Function from [privacy-path.js](privacy-path.js), publish it to LIVE and associate it with the default behavior's **viewer request** event. The function redirects `/privacy` to its canonical slash URL and maps `/privacy/` to the S3 key `privacy/index.html`. The default root object handles the site root.
7. Grant this distribution read access by adding the following statement to the bucket policy. Replace the account and distribution placeholders. The deployment role separately needs bucket listing, object upload and CloudFront invalidation permissions. [AWS origin access documentation](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/private-content-restricting-access-to-s3.html)

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Sid": "ReadFromTriviaDistribution",
    "Effect": "Allow",
    "Principal": {"Service": "cloudfront.amazonaws.com"},
    "Action": "s3:GetObject",
    "Resource": "arn:aws:s3:::trivia.tinkernorth.com/*",
    "Condition": {
      "StringEquals": {
        "AWS:SourceArn": "arn:aws:cloudfront::ACCOUNT_ID:distribution/DISTRIBUTION_ID"
      }
    }
  }]
}
```

In the authoritative DNS zone for `tinkernorth.com`, create a Route 53 **A alias** for `trivia.tinkernorth.com` pointing to this CloudFront distribution. Add the **AAAA alias** if IPv6 is enabled. A different DNS provider can use a CNAME for this subdomain pointing to CloudFront's assigned hostname.

## Publish an approved bundle

From the content repository, build the bundle and run the local content check described in its README. Set the shell variables to the owner-approved profile and trivia distribution ID. The bucket defaults to `trivia.tinkernorth.com`.

```sh
python3 scripts/build_bundle.py
AWS_PROFILE="<profile>" CLOUDFRONT_DISTRIBUTION_ID="<distribution-id>" ./deploy.sh
```

The script verifies the media hashes, uploads each media type with its proper MIME type and a one-year immutable cache, then uploads licences, credits, pages and packs. The catalog goes last. JSON and HTML stay fresh for five minutes. Existing hashed objects stay available to people playing from older pack documents. Keep deployments serialized.

The final command invalidates the catalog, the pack JSON directory, both page paths, credits and licences. CloudFront interprets an asterisk as a wildcard only at the end of a path. The catalog path and `/v1/packs/*` therefore cover every catalog and pack JSON in this bundle. `/privacy/*` covers the canonical URL and its rewritten index. [CloudFront invalidation paths](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/invalidation-specifying-objects.html)

Once the invalidation completes, inspect the live catalog, privacy page and a hashed media URL. The catalog should return HTTP 200 with `application/json` and `public, max-age=300`. The privacy URL should display the complete policy with `text/html`. A hashed media URL should return its declared MIME type and `public, max-age=31536000, immutable`. The app's server checker can then verify the live packs.

```sh
python3 ../trivia-android/scripts/check_trivia_server.py --strict https://trivia.tinkernorth.com
```
